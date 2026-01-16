# The MIT License (MIT)
# Copyright © 2023 Data Universe

# Permission is hereby granted, free of charge, to any person obtaining a copy of this software and associated
# documentation files (the “Software”), to deal in the Software without restriction, including without limitation
# the rights to use, copy, modify, merge, publish, distribute, sublicense, and/or sell copies of the Software,
# and to permit persons to whom the Software is furnished to do so, subject to the following conditions:

# The above copyright notice and this permission notice shall be included in all copies or substantial portions of
# the Software.

# THE SOFTWARE IS PROVIDED “AS IS”, WITHOUT WARRANTY OF ANY KIND, EXPRESS OR IMPLIED, INCLUDING BUT NOT LIMITED TO
# THE WARRANTIES OF MERCHANTABILITY, FITNESS FOR A PARTICULAR PURPOSE AND NONINFRINGEMENT. IN NO EVENT SHALL
# THE AUTHORS OR COPYRIGHT HOLDERS BE LIABLE FOR ANY CLAIM, DAMAGES OR OTHER LIABILITY, WHETHER IN AN ACTION
# OF CONTRACT, TORT OR OTHERWISE, ARISING FROM, OUT OF OR IN CONNECTION WITH THE SOFTWARE OR THE USE OR OTHER
# DEALINGS IN THE SOFTWARE.

import asyncio
from collections import defaultdict
import contextlib
import copy
import sys
import threading
import time
import traceback
import typing
import bittensor as bt
import datetime as dt
from common import constants, utils
from common.data import CompressedMinerIndex, TimeBucket
from common.protocol import (
    GetDataEntityBucket,
    GetMinerIndex,
    GetContentsByBuckets,
    REQUEST_LIMIT_BY_TYPE_PER_PERIOD,
)

from scraping.config.config_reader import ConfigReader
from scraping.coordinator import ScraperCoordinator
from scraping.provider import ScraperProvider
from storage.miner.sqlite_miner_storage import SqliteMinerStorage
from neurons.config import NeuronType, check_config, create_config
from common.api_client import (
    ListActiveJobsRequest,
    DataUniverseApiClient,
    OnDemandJob,
    OnDemandJobPayloadReddit,
    OnDemandJobPayloadX,
    OnDemandMinerUpload,
)
from upload_utils.s3_uploader import S3PartitionedUploader
from dynamic_desirability.desirability_retrieval import run_retrieval_from_api

from common.data import DataLabel, DataSource, DataEntity
from common.protocol import OnDemandRequest
from common.date_range import DateRange
from scraping.scraper import ScrapeConfig, ScraperId

from scraping.x.apidojo_scraper import ApiDojoTwitterScraper
from scraping.reddit.reddit_custom_scraper import RedditCustomScraper
from scraping.reddit.reddit_json_scraper import RedditJsonScraper
import json

from vali_utils.on_demand.output_models import create_organic_output_dict

# Enable logging to the miner TODO move it to some different location
bt.logging.set_info(True)
bt.logging.set_debug(True)


class Miner:
    """The Glorious Miner."""

    def __init__(self, config=None):
        self.config = copy.deepcopy(config or create_config(NeuronType.MINER))
        check_config(self.config)

        bt.logging(config=self.config, logging_dir=self.config.full_path)
        bt.logging.info(self.config)
        self.use_uploader = self.config.use_uploader
        self.use_gravity_retrieval = self.config.gravity

        # The wallet holds the cryptographic key pairs for the miner.
        self.wallet = bt.wallet(config=self.config)
        bt.logging.info(f"Wallet: {self.wallet}.")

        if self.config.offline:
            bt.logging.success(
                "Running in offline mode. Skipping bittensor object setup and axon creation."
            )

            self.uid = 0  # Offline mode so assume it's == 0
        else:
            # The subtensor is our connection to the Bittensor blockchain.
            self.subtensor = bt.subtensor(config=self.config)
            bt.logging.info(f"Subtensor: {self.subtensor}.")

            # The metagraph holds the state of the network, letting us know about other validators and miners.
            self.metagraph = self.subtensor.metagraph(self.config.netuid)
            bt.logging.info(f"Metagraph: {self.metagraph}.")

            # Each miner gets a unique identity (UID) in the network for differentiation.
            # TODO: Stop doing meaningful work in the constructor to make neurons more testable.
            if self.wallet.hotkey.ss58_address in self.metagraph.hotkeys:
                self.uid = self.metagraph.hotkeys.index(self.wallet.hotkey.ss58_address)
                bt.logging.info(
                    f"Running neuron on subnet: {self.config.netuid} with uid {self.uid} using network: {self.subtensor.chain_endpoint}."
                )
            else:
                self.uid = 0
                bt.logging.warning(
                    f"Hotkey {self.wallet.hotkey.ss58_address} not found in metagraph. Assuming this is a test."
                )

            self.last_sync_timestamp = dt.datetime.min
            self.step = 0

            # The axon handles request processing, allowing validators to send this miner requests.
            self.axon = bt.axon(wallet=self.wallet, port=self.config.axon.port)

            # Attach determiners which functions are called when servicing a request.
            bt.logging.info("Attaching forward function to miner axon.")
            self.axon.attach(
                forward_fn=self.get_index,
                blacklist_fn=self.get_index_blacklist,
                priority_fn=self.get_index_priority,
            ).attach(
                forward_fn=self.get_data_entity_bucket,
                blacklist_fn=self.get_data_entity_bucket_blacklist,
                priority_fn=self.get_data_entity_bucket_priority,
            ).attach(
                forward_fn=self.get_contents_by_buckets,
                blacklist_fn=self.get_contents_by_buckets_blacklist,
                priority_fn=self.get_contents_by_buckets_priority,
            )

            bt.logging.success(f"Axon created: {self.axon}.")

        # Instantiate runners.
        self.should_exit: bool = False
        self.is_running: bool = False
        self.thread: threading.Thread = None
        self.compressed_index_refresh_thread: threading.Thread = None
        self.lookup_thread: threading.Thread = None
        self.s3_partitioned_thread: threading.Thread = None

        self.lock = threading.RLock()
        self.vpermit_rao_limit = self.config.vpermit_rao_limit

        if self.use_uploader and not self.config.offline:
            self.s3_partitioned_uploader = S3PartitionedUploader(
                db_path=self.config.neuron.database_name,
                subtensor=self.subtensor,
                wallet=self.wallet,
                s3_auth_url=self.config.s3_auth_url,
                state_file=self.config.miner_upload_state_file,
            )

        # Instantiate storage.
        self.storage = SqliteMinerStorage(
            self.config.neuron.database_name,
            self.config.neuron.max_database_size_gb_hint,
        )

        bt.logging.success(
            f"Successfully connected to miner storage: {self.config.neuron.database_name}."
        )

        # Configure the ScraperCoordinator
        bt.logging.info(
            f"Loading scraping config from {self.config.neuron.scraping_config_file}."
        )
        scraping_config = ConfigReader.load_config(
            self.config.neuron.scraping_config_file
        )
        bt.logging.success(f"Loaded scraping config: {scraping_config}.")

        self.scraping_coordinator = ScraperCoordinator(
            scraper_provider=ScraperProvider(),
            miner_storage=self.storage,
            config=scraping_config,
        )

        # Configure per hotkey per request limits.
        self.request_lock = threading.RLock()
        self.last_cleared_request_limits = dt.datetime.now()
        self.requests_by_type_by_hotkey = defaultdict(lambda: defaultdict(lambda: 0))

        self.data_universe_api_base_url = self.config.s3_auth_url
        self.verify_ssl = "localhost" not in self.data_universe_api_base_url
        bt.logging.info(
            f"Using Data Universe API URL: {self.data_universe_api_base_url}, {self.verify_ssl=}"
        )

        self.on_demand_thread: threading.Thread = None
        self.on_demand_job_queue: asyncio.Queue[OnDemandJob] = asyncio.Queue()
        self.processed_job_ids_cache = utils.LRUSet(capacity=10_000)

    def refresh_index(self):
        """
        Refreshes the cached compressed miner index periodically off the hot path of GetMinerIndex requests.
        """
        while not self.should_exit:
            try:
                refresh_start = time.time()
                refresh_time = dt.datetime.now(dt.timezone.utc)
                
                bt.logging.info(
                    f"🔄 [{refresh_time.strftime('%Y-%m-%d %H:%M:%S UTC')}] Starting index refresh..."
                )
                
                # Refresh the index if it hasn't been refreshed in the configured time period.
                refreshed = self.storage.refresh_compressed_index(
                    time_delta=constants.MINER_CACHE_FRESHNESS
                )
                
                refresh_duration = time.time() - refresh_start
                
                if refreshed:
                    # Get index stats
                    index = self.storage.get_compressed_index(bucket_count_limit=1000)
                    bucket_count = CompressedMinerIndex.bucket_count(index)
                    index_size = CompressedMinerIndex.size_bytes(index)
                    
                    bt.logging.success(
                        f"✅ [{dt.datetime.now(dt.timezone.utc).strftime('%Y-%m-%d %H:%M:%S UTC')}] Index refresh completed:\n"
                        f"   └─ Buckets: {bucket_count:,}\n"
                        f"   └─ Size: {index_size:,} bytes ({index_size/1024/1024:.2f} MB)\n"
                        f"   └─ Duration: {refresh_duration:.3f}s"
                    )
                else:
                    bt.logging.trace(
                        f"⏭️ [{dt.datetime.now(dt.timezone.utc).strftime('%Y-%m-%d %H:%M:%S UTC')}] Index still fresh, skipping refresh"
                    )
                
                # Wait freshness period + 1 minute to try refreshing again.
                # Wait the additional minute to ensure that the next refresh sees a 'stale' index.
                time.sleep(
                    (
                        constants.MINER_CACHE_FRESHNESS + dt.timedelta(minutes=1)
                    ).total_seconds()
                )
            # In case of unforeseen errors, the refresh thread will log the error and continue operations.
            except Exception as e:
                bt.logging.error(
                    f"❌ [{dt.datetime.now(dt.timezone.utc).strftime('%Y-%m-%d %H:%M:%S UTC')}] Index refresh error: {e}"
                )
                bt.logging.error(traceback.format_exc())
                # Sleep 5 minutes to avoid constant refresh attempts if they are consistently erroring.
                time.sleep(60 * 5)

    def get_updated_lookup(self):
        if not self.use_gravity_retrieval:
            bt.logging.info("⚠️ WARNING: Gravity lookup retrieval is not enabled. You're missing dynamic desirability updates!")
            bt.logging.info("Enable with --gravity=True flag for better scoring")
            return

        # Update more frequently to catch new high-value jobs quickly
        update_interval = 900  # 15 minutes instead of 20

        while not self.should_exit:
            try:
                bt.logging.info("Retrieving the latest dynamic lookup from API...")

                async def _fetch_dd_list():
                    async with self._on_demand_client() as client:
                        return await run_retrieval_from_api(client, mode="miner")

                model = asyncio.run(_fetch_dd_list())
                
                bt.logging.info(
                    f"✅ New desirable data list has been written to total.json at {dt.datetime.utcnow()}"
                )
                
                # Log summary of current priorities
                if model and hasattr(model, 'jobs'):
                    bt.logging.info(f"Current dynamic desirability jobs: {len(model.jobs)} active")

                # Sleep for 15 minutes before next update
                bt.logging.info(f"Sleeping for {update_interval // 60} minutes until next DD update...")
                time.sleep(update_interval)

            except Exception as e:
                bt.logging.error(f"Error in get_updated_lookup: {str(e)}")
                bt.logging.exception("Exception details:")
                # Shorter retry on error (don't wait 5 minutes)
                bt.logging.info("Retrying in 2 minutes...")
                time.sleep(120)

    def cleanup_old_data(self):
        """Periodically clean up data older than 30 days (gets 0 score anyway)"""
        # Wait 1 hour before first cleanup
        time.sleep(dt.timedelta(hours=1).total_seconds())
        
        while not self.should_exit:
            try:
                bt.logging.info("🧹 Starting old data cleanup...")
                
                # Calculate cutoff date (30 days old = 0 score)
                cutoff_date = dt.datetime.now(dt.timezone.utc) - dt.timedelta(days=constants.DATA_ENTITY_BUCKET_AGE_LIMIT_DAYS)
                cutoff_timebucket = TimeBucket.from_datetime(cutoff_date)
                
                # Query database for old data count and delete
                deleted_count = self.storage.delete_old_data(cutoff_timebucket.id)
                
                if deleted_count > 0:
                    bt.logging.info(f"✅ Cleaned up {deleted_count} old data entities (>{constants.DATA_ENTITY_BUCKET_AGE_LIMIT_DAYS} days)")
                else:
                    bt.logging.info("✅ No old data to clean up")
                    
                # Also check database size
                db_size_gb = self.storage.get_database_size_gb()
                max_size_gb = self.config.neuron.max_database_size_gb_hint
                usage_percent = (db_size_gb / max_size_gb) * 100
                
                bt.logging.info(
                    f"💾 Database size: {db_size_gb:.2f} GB / {max_size_gb} GB ({usage_percent:.1f}%)"
                )
                
                if usage_percent > 90:
                    bt.logging.warning(
                        "⚠️ Database approaching size limit! Consider increasing max_database_size_gb_hint"
                    )
                
            except Exception as e:
                bt.logging.error(f"Error in data cleanup: {e}")
                bt.logging.error(traceback.format_exc())
            
            # Run cleanup daily
            time.sleep(dt.timedelta(days=1).total_seconds())

    def upload_s3_partitioned(self):
        """Upload DD data to S3 in partitioned format"""
        # Start uploading sooner to build S3 credibility faster
        time_sleep_val = dt.timedelta(minutes=10).total_seconds()  # Reduced from 30
        time.sleep(time_sleep_val)

        while not self.should_exit:
            try:
                bt.logging.info("Starting S3 partitioned upload for DD data")
                success = self.s3_partitioned_uploader.upload_dd_data()
                
                if success:
                    bt.logging.success("S3 partitioned upload completed successfully")
                    # Add metrics for monitoring
                    bt.logging.info(f"S3 upload cycle completed at {dt.datetime.utcnow()}")
                else:
                    bt.logging.warning(
                        "S3 partitioned upload completed with some failures - check data quality!"
                    )
                    # Alert on failures (critical for S3 boost)
                    
            except Exception as e:
                bt.logging.error(f"S3 upload error: {e}")
                bt.logging.error(traceback.format_exc())
                # Don't let one failure stop future uploads
                bt.logging.info("Will retry S3 upload in next cycle")

            # Upload more frequently (every 90 minutes instead of 2 hours)
            # This ensures fresher S3 data and more frequent validation opportunities
            time_sleep_val = dt.timedelta(minutes=90).total_seconds()
            time.sleep(time_sleep_val)

    def run_on_demand(self):
        loop = asyncio.new_event_loop()
        asyncio.set_event_loop(loop)

        poll_task = loop.create_task(self.poll_on_demand_active_jobs())
        process_task = loop.create_task(self.process_on_demand_jobs_queue())

        try:
            loop.run_forever()
        finally:
            loop.close()
            loop = None

    def run(self):
        """
        Initiates and manages the main loop for the miner.
        """

        if self.config.offline:
            bt.logging.success("Running in offline mode. Skipping axon serving.")
        else:
            # Check that miner is registered on the network.
            self.sync()

            # Serve passes the axon information to the network + netuid we are hosting on.
            # This will auto-update if the axon port of external ip have changed.
            bt.logging.info(
                f"Serving miner axon {self.axon} on network: {self.config.subtensor.chain_endpoint} with netuid: {self.config.netuid}."
            )
            self.axon.serve(netuid=self.config.netuid, subtensor=self.subtensor)

            # Start  starts the miner's axon, making it active on the network.
            self.axon.start()

            self.last_sync_timestamp = dt.datetime.now()
            bt.logging.success(f"Miner starting at {self.last_sync_timestamp}.")

        self.scraping_coordinator.run_in_background_thread()

        while not self.should_exit:
            # This loop maintains the miner's operations until intentionally stopped.
            try:
                # In offline mode we just idle while the scraping_coordinator runs.
                if self.config.offline:
                    while not self.should_exit:
                        time.sleep(12)
                else:
                    # Epoch length defaults to 100 blocks at 12 seconds each for 20 minutes.
                    while dt.datetime.now() - self.last_sync_timestamp < (
                        dt.timedelta(seconds=12 * self.config.neuron.epoch_length)
                    ):
                        # Wait before checking again.
                        time.sleep(12)

                        # Check if we should exit.
                        if self.should_exit:
                            break

                    # Sync metagraph.
                    self.sync()

                    self._log_status(self.step)

                    self.last_sync_timestamp = dt.datetime.now()
                    self.step += 1

            # If someone intentionally stops the miner, it'll safely terminate operations.
            except KeyboardInterrupt:
                if not self.config.offline:
                    self.axon.stop()
                self.scraping_coordinator.stop()
                bt.logging.success("Miner killed by keyboard interrupt.")
                sys.exit()

            # In case of unforeseen errors, the miner will log the error and continue operations.
            except Exception as e:
                bt.logging.error(traceback.format_exc())

    def _on_demand_client(self) -> DataUniverseApiClient:
        return DataUniverseApiClient(
            base_url=self.data_universe_api_base_url,
            verify_ssl=self.verify_ssl,
            keypair=self.wallet.hotkey,
        )

    async def poll_on_demand_active_jobs(self):
        while not self.should_exit:
            try:
                poll_time = dt.datetime.now(dt.timezone.utc)
                since = poll_time - dt.timedelta(minutes=2)
                
                bt.logging.info(
                    f"🔍 [{poll_time.strftime('%Y-%m-%d %H:%M:%S UTC')}] Polling OnDemand jobs (since: {since.strftime('%H:%M:%S')})"
                )

                async with self._on_demand_client() as client:
                    active_jobs_response = await client.miner_list_active_jobs(
                        req=ListActiveJobsRequest(since=since)
                    )
                
                bt.logging.info(
                    f"📊 [{dt.datetime.now(dt.timezone.utc).strftime('%Y-%m-%d %H:%M:%S UTC')}] OnDemand poll results:\n"
                    f"   └─ Total jobs: {len(active_jobs_response.jobs)}\n"
                    f"   └─ Already processed: {len([j for j in active_jobs_response.jobs if j.id in self.processed_job_ids_cache])}"
                )
                
            except Exception as e:
                bt.logging.error(
                    f"❌ [{dt.datetime.now(dt.timezone.utc).strftime('%Y-%m-%d %H:%M:%S UTC')}] Failed to list active jobs: {e}"
                )
                await asyncio.sleep(5.0)
                continue

            try:
                jobs_to_process = [
                    job
                    for job in active_jobs_response.jobs
                    if job.id not in self.processed_job_ids_cache
                ]

                if len(jobs_to_process) > 0:
                    bt.logging.info(
                        f"➕ [{dt.datetime.now(dt.timezone.utc).strftime('%Y-%m-%d %H:%M:%S UTC')}] Adding {len(jobs_to_process)} new jobs to queue:\n"
                        + "\n".join([f"   └─ Job ID: {job.id}, Platform: {job.job.platform}, Limit: {job.limit}, Expires: {job.expire_at.strftime('%H:%M:%S')}" 
                                    for job in jobs_to_process[:5]])
                        + (f"\n   └─ ... and {len(jobs_to_process) - 5} more" if len(jobs_to_process) > 5 else "")
                    )

                for job in jobs_to_process:
                    await self.on_demand_job_queue.put(job)
                    self.processed_job_ids_cache.add(job.id)
                    
            except Exception as e:
                bt.logging.error(
                    f"❌ [{dt.datetime.now(dt.timezone.utc).strftime('%Y-%m-%d %H:%M:%S UTC')}] Failed to add to queue: {e}"
                )

            await asyncio.sleep(5.0)

    async def process_on_demand_jobs_queue(self):
        while not self.should_exit:
            try:
                job_request = await asyncio.wait_for(
                    self.on_demand_job_queue.get(), timeout=20.0
                )
                # or await task if you get rate limited / want to process 1 at a time
            except asyncio.TimeoutError:
                continue
            except Exception:
                bt.logging.exception("Failed to get item from on_demand_job_queue")
                continue

            try:
                # miner tune this on how fast you can process a job
                process_on_demand_minimum_duration = dt.timedelta(seconds=5)
                has_enough_time_to_process = (
                    dt.datetime.now(dt.timezone.utc)
                    + process_on_demand_minimum_duration
                    >= job_request.expire_at
                )
                if has_enough_time_to_process:
                    bt.logging.warning(
                        f"Not enough time to process job that expires at {job_request.expire_at}"
                    )
                    continue

                task = self.scrape_on_demand_job(job_request=job_request)
                asyncio.create_task(task)
                # or
                # await task
                # if you want to process 1-1 instead of all in parallel
            except:
                bt.logging.exception("Failed to process item from on_demand_job_queue")

    async def scrape_on_demand_job(self, job_request: OnDemandJob):
        # Track performance for optimization
        job_start_time = dt.datetime.now(dt.timezone.utc)
        
        try:
            bt.logging.info(
                f"🚀 Starting on demand scrape for job with id {job_request.id}:\n\n {job_request}"
            )
            
            # Calculate time remaining
            time_to_expiry = (job_request.expire_at - dt.datetime.now(dt.timezone.utc)).total_seconds()
            bt.logging.info(f"Time until expiry: {time_to_expiry:.1f} seconds")

            # map job request to existing synapse on demand
            usernames: typing.Optional[typing.List[str]] = []
            keywords: typing.Optional[typing.List[str]] = []
            url: typing.Optional[str] = None

            data_source: DataSource
            if job_request.job.platform == "x":
                data_source = DataSource.X
                x_job: OnDemandJobPayloadX = job_request.job
                usernames = x_job.usernames
                keywords = x_job.keywords
                url = x_job.url

            if job_request.job.platform == "reddit":
                data_source = DataSource.REDDIT
                rd_job: OnDemandJobPayloadReddit = job_request.job
                usernames = rd_job.usernames

                if rd_job.subreddit:
                    keywords = [rd_job.subreddit]

                if rd_job.keywords:
                    keywords.extend(rd_job.keywords)

            # process
            synapse_resp = await self.loop_poll_on_demand_active_jobs(
                synapse=OnDemandRequest(
                    source=data_source,
                    limit=job_request.limit,
                    start_date=(
                        job_request.start_date.isoformat()
                        if job_request.start_date
                        else None
                    ),
                    end_date=(
                        job_request.end_date.isoformat()
                        if job_request.end_date
                        else None
                    ),
                    keyword_mode=job_request.keyword_mode,
                    usernames=usernames if usernames is not None else [],
                    keywords=keywords if keywords is not None else [],
                    url=url,
                    data=[],
                ),
                reraise_instead_of_return_empty=True,
            )

            data = synapse_resp.data
            
            # Log performance metrics
            scrape_duration = (dt.datetime.now(dt.timezone.utc) - job_start_time).total_seconds()
            bt.logging.info(
                f"⏱️ Scraped {len(data)} entities in {scrape_duration:.2f} seconds for job_id: {job_request.id}"
            )
            
            # Warn if slow (affects speed multiplier)
            if scrape_duration > 30:
                bt.logging.warning(f"⚠️ Slow scrape time ({scrape_duration:.1f}s) - will reduce speed multiplier!")
                bt.logging.warning("Consider optimizing scraper or caching data")
            
            # Check volume vs limit
            volume_percentage = (len(data) / job_request.limit * 100) if job_request.limit > 0 else 100
            bt.logging.info(f"📊 Volume: {len(data)}/{job_request.limit} ({volume_percentage:.1f}%)")
            
            if volume_percentage < 50:
                bt.logging.warning(f"⚠️ Low volume ({volume_percentage:.1f}%) - will reduce volume multiplier!")
            
            bt.logging.debug(
                f"Scraped (through synapse) on demand data entities for job_id: {job_request.id}"
            )

            miner_upload = OnDemandMinerUpload(data_entities=data)
            bt.logging.debug(f"\nprocessed data (DataContent form): {miner_upload}")

            bt.logging.info(
                f"📤 Submitting and uploading data for job with id: {job_request.id}"
            )
            try:
                async with self._on_demand_client() as client:
                    await client.miner_submit_and_upload(
                        job_id=job_request.id, data=miner_upload
                    )
                
                # Log final timing
                total_duration = (dt.datetime.now(dt.timezone.utc) - job_start_time).total_seconds()
                bt.logging.success(
                    f"✅ OnDemand job {job_request.id} completed in {total_duration:.2f}s total"
                )
                
                # Estimate reward multipliers
                speed_mult = max(0.1, min(1.0, 1.0 - (total_duration / 120)))
                volume_mult = min(1.0, len(data) / job_request.limit) if job_request.limit > 0 else 1.0
                estimated_reward = 200_000_000 * speed_mult * volume_mult
                
                bt.logging.info(
                    f"💰 Estimated OnDemand reward: {estimated_reward:,.0f} "
                    f"(speed: {speed_mult:.2f}, volume: {volume_mult:.2f})"
                )
                
            except Exception as upload_error:
                bt.logging.exception(
                    f"Failed to submit and upload data for job with {job_request.id}: {upload_error}"
                )
        except:
            bt.logging.exception("Failed to process scrape on demand job")

    def run_in_background_thread(self):
        """
        Starts the miner's operations in a separate background thread.
        This is useful for non-blocking operations.
        """
        if not self.is_running:
            bt.logging.debug("Starting miner in background thread.")
            self.should_exit = False
            
            # Main run thread
            self.thread = threading.Thread(target=self.run, daemon=True)
            self.thread.start()
            
            # Index refresh thread
            self.compressed_index_refresh_thread = threading.Thread(
                target=self.refresh_index, daemon=True
            )
            self.compressed_index_refresh_thread.start()
            
            # Dynamic desirability lookup thread
            self.lookup_thread = threading.Thread(
                target=self.get_updated_lookup, daemon=True
            )
            self.lookup_thread.start()

            # S3 upload thread (if enabled)
            if self.use_uploader and not self.config.offline:
                self.s3_partitioned_thread = threading.Thread(
                    target=self.upload_s3_partitioned, daemon=True
                )
                self.s3_partitioned_thread.start()
                bt.logging.success("✅ S3 uploader thread started - critical for S3 boost!")
            else:
                bt.logging.warning("⚠️ S3 uploader disabled - you're missing up to 200M score boost!")
                bt.logging.warning("Enable with --use_uploader=True flag")

            # OnDemand thread
            self.on_demand_thread = threading.Thread(
                target=self.run_on_demand, daemon=True
            )
            self.on_demand_thread.start()
            bt.logging.success("✅ OnDemand thread started - critical for OnDemand boost!")
            
            # Data cleanup thread
            self.cleanup_thread = threading.Thread(
                target=self.cleanup_old_data, daemon=True
            )
            self.cleanup_thread.start()
            bt.logging.info("✅ Data cleanup thread started")

            self.is_running = True
            bt.logging.success("🚀 All miner threads started successfully!")
            bt.logging.info("Monitor logs for score, credibility, and boost information")

    def stop_run_thread(self):
        """
        Stops the miner's operations that are running in the background thread.
        """
        if self.is_running:
            bt.logging.debug("Stopping miner in background thread.")
            self.should_exit = True
            self.thread.join(5)
            self.compressed_index_refresh_thread.join(5)
            
            if hasattr(self, 's3_partitioned_thread'):
                self.s3_partitioned_thread.join(5)
                
            self.lookup_thread.join(5)
            self.on_demand_thread.join(5)
            
            # Stop cleanup thread
            if hasattr(self, 'cleanup_thread'):
                self.cleanup_thread.join(5)

            self.is_running = False
            bt.logging.debug("Stopped")

    def __enter__(self):
        """
        Starts the miner's operations in a background thread upon entering the context.
        This method facilitates the use of the miner in a 'with' statement.
        """
        self.run_in_background_thread()
        return self

    def __exit__(self, exc_type, exc_value, traceback):
        """
        Stops the miner's background operations upon exiting the context.
        This method facilitates the use of the miner in a 'with' statement.

        Args:
            exc_type: The type of the exception that caused the context to be exited.
                      None if the context was exited without an exception.
            exc_value: The instance of the exception that caused the context to be exited.
                       None if the context was exited without an exception.
            traceback: A traceback object encoding the stack trace.
                       None if the context was exited without an exception.
        """
        self.stop_run_thread()

    def resync_metagraph(self):
        """Resyncs the metagraph and updates the hotkeys and moving averages based on the new metagraph."""
        resync_time = dt.datetime.now(dt.timezone.utc)
        bt.logging.info(f"🔄 [{resync_time.strftime('%Y-%m-%d %H:%M:%S UTC')}] Resyncing metagraph...")

        # Sync the metagraph.
        new_metagraph = self.subtensor.metagraph(netuid=self.config.netuid)
        
        # Get miner stats before and after
        old_block = self.metagraph.block.item() if hasattr(self, 'metagraph') else 0
        new_block = new_metagraph.block.item()
        
        with self.lock:
            self.metagraph = new_metagraph

        bt.logging.success(
            f"✅ [{dt.datetime.now(dt.timezone.utc).strftime('%Y-%m-%d %H:%M:%S UTC')}] Metagraph resynced:\n"
            f"   └─ Block: {old_block} → {new_block} (+{new_block - old_block})\n"
            f"   └─ Total neurons: {len(new_metagraph.hotkeys)}\n"
            f"   └─ Your UID: {self.uid}"
        )

    def _log_status(self, step: int):
        """Logs a comprehensive summary of the miner status in the subnet."""
        status_time = dt.datetime.now(dt.timezone.utc)
        
        # Calculate position and relative incentive
        relative_incentive = self.metagraph.I[self.uid].item() / max(self.metagraph.I)
        incentive_and_hk = zip(self.metagraph.I, self.metagraph.hotkeys)
        incentive_and_hk = sorted(incentive_and_hk, key=lambda x: x[0], reverse=True)
        position = -1
        for i, (_, hk) in enumerate(incentive_and_hk):
            if hk == self.wallet.hotkey.ss58_address:
                position = i
                break
        
        # Get data health metrics
        try:
            index = self.storage.get_compressed_index(bucket_count_limit=1000)
            bucket_count = CompressedMinerIndex.bucket_count(index)
            index_size = CompressedMinerIndex.size_bytes(index)
            db_size_gb = self.storage.get_database_size_gb()
            max_db_size = self.config.neuron.max_database_size_gb_hint
            db_usage_pct = (db_size_gb / max_db_size) * 100
        except Exception as e:
            bucket_count = 0
            index_size = 0
            db_size_gb = 0
            db_usage_pct = 0
            bt.logging.debug(f"Could not retrieve data status: {e}")
        
        # Create comprehensive status log
        status_log = f"""
╔══════════════════════════════════════════════════════════════════════════════╗
║ 📊 MINER STATUS REPORT - [{status_time.strftime('%Y-%m-%d %H:%M:%S UTC')}]
╠══════════════════════════════════════════════════════════════════════════════╣
║ 🔗 NETWORK METRICS
║    └─ Step: {step}
║    └─ Block: {self.metagraph.block.item():,}
║    └─ Network UID: {self.uid}
║    └─ Total Neurons: {len(self.metagraph.hotkeys)}
║
║ 💰 PERFORMANCE METRICS
║    └─ Position: #{position + 1} / {len(self.metagraph.hotkeys)}
║    └─ Incentive: {self.metagraph.I[self.uid]:.6f}
║    └─ Relative Incentive: {relative_incentive:.4f} ({relative_incentive*100:.2f}%)
║    └─ Emission: {self.metagraph.E[self.uid]:.6f} TAO
║    └─ Stake: {self.metagraph.S[self.uid]:.4f} TAO
║
║ 📦 DATA METRICS
║    └─ Total Buckets: {bucket_count:,}
║    └─ Index Size: {index_size:,} bytes ({index_size/1024/1024:.2f} MB)
║    └─ Database Size: {db_size_gb:.2f} GB / {max_db_size} GB ({db_usage_pct:.1f}%)
║
║ ⚙️  SYSTEM STATUS
║    └─ Hotkey: {self.wallet.hotkey.ss58_address}
║    └─ Uptime Step: {step}
║    └─ S3 Uploader: {'✅ Enabled' if self.use_uploader else '❌ Disabled'}
║    └─ Gravity Retrieval: {'✅ Enabled' if self.use_gravity_retrieval else '❌ Disabled'}
╚══════════════════════════════════════════════════════════════════════════════╝
"""
        bt.logging.info(status_log)
        
        # Add warnings if needed
        if bucket_count < 100:
            bt.logging.warning(
                f"⚠️ [{status_time.strftime('%Y-%m-%d %H:%M:%S UTC')}] Low bucket count ({bucket_count}) - consider scraping more data!"
            )
        elif bucket_count > 300_000:
            bt.logging.warning(
                f"⚠️ [{status_time.strftime('%Y-%m-%d %H:%M:%S UTC')}] High bucket count ({bucket_count:,}) - approaching limit! Consider data cleanup."
            )
        
        if db_usage_pct > 90:
            bt.logging.warning(
                f"⚠️ [{status_time.strftime('%Y-%m-%d %H:%M:%S UTC')}] Database usage high ({db_usage_pct:.1f}%) - approaching limit!"
            )
        
        if position > len(self.metagraph.hotkeys) * 0.75:
            bt.logging.warning(
                f"⚠️ [{status_time.strftime('%Y-%m-%d %H:%M:%S UTC')}] Position is in bottom 25% - consider optimizing!"
            )

    async def get_index(self, synapse: GetMinerIndex) -> GetMinerIndex:
        """Runs after the GetMinerIndex synapse has been deserialized (i.e. after synapse.data is available)."""
        request_time = dt.datetime.now(dt.timezone.utc)
        request_start = time.time()
        
        bt.logging.info(
            f"📥 [{request_time.strftime('%Y-%m-%d %H:%M:%S UTC')}] GetMinerIndex request from {synapse.dendrite.hotkey}"
        )

        # Only synapse.version 4 is supported at this time.
        if synapse.version < 4:
            bt.logging.error(
                f"❌ [{request_time.strftime('%Y-%m-%d %H:%M:%S UTC')}] Unsupported protocol version: {synapse.version}"
            )
            return synapse

        # Return the appropriate amount of max buckets based on protocol of the requesting validator.
        compressed_index = self.storage.get_compressed_index(
            bucket_count_limit=constants.DATA_ENTITY_BUCKET_COUNT_LIMIT_PER_MINER_INDEX_PROTOCOL_4
        )
        synapse.compressed_index_serialized = compressed_index.model_dump_json()
        
        duration = time.time() - request_start
        response_time = dt.datetime.now(dt.timezone.utc)
        
        bt.logging.success(
            f"📤 [{response_time.strftime('%Y-%m-%d %H:%M:%S UTC')}] Returning compressed miner index:\n"
            f"   └─ Validator: {synapse.dendrite.hotkey}\n"
            f"   └─ Size: {CompressedMinerIndex.size_bytes(compressed_index):,} bytes\n"
            f"   └─ Buckets: {CompressedMinerIndex.bucket_count(compressed_index):,}\n"
            f"   └─ Duration: {duration:.3f}s"
        )

        synapse.version = constants.PROTOCOL_VERSION

        return synapse

    async def get_index_blacklist(
        self, synapse: GetMinerIndex
    ) -> typing.Tuple[bool, str]:
        return self.default_blacklist(synapse)

    async def get_index_priority(self, synapse: GetMinerIndex) -> float:
        return self.default_priority(synapse)

    async def get_data_entity_bucket(
        self, synapse: GetDataEntityBucket
    ) -> GetDataEntityBucket:
        """Runs after the GetDataEntityBucket synapse has been deserialized (i.e. after synapse.data is available)."""
        request_time = dt.datetime.now(dt.timezone.utc)
        request_start = time.time()
        
        bt.logging.info(
            f"📥 [{request_time.strftime('%Y-%m-%d %H:%M:%S UTC')}] GetDataEntityBucket request:\n"
            f"   └─ Validator: {synapse.dendrite.hotkey}\n"
            f"   └─ Bucket ID: {str(synapse.data_entity_bucket_id)}\n"
            f"   └─ Source: {synapse.data_entity_bucket_id.source}\n"
            f"   └─ Label: {synapse.data_entity_bucket_id.label}\n"
            f"   └─ TimeBucket: {synapse.data_entity_bucket_id.time_bucket.id}"
        )

        # List all the data entities that this miner has for the requested DataEntityBucket.
        synapse.data_entities = self.storage.list_data_entities_in_data_entity_bucket(
            synapse.data_entity_bucket_id
        )
        synapse.version = constants.PROTOCOL_VERSION

        duration = time.time() - request_start
        response_time = dt.datetime.now(dt.timezone.utc)
        total_size = sum(entity.content_size_bytes for entity in synapse.data_entities)
        
        bt.logging.success(
            f"📤 [{response_time.strftime('%Y-%m-%d %H:%M:%S UTC')}] Returning DataEntityBucket:\n"
            f"   └─ Validator: {synapse.dendrite.hotkey}\n"
            f"   └─ Bucket ID: {str(synapse.data_entity_bucket_id)}\n"
            f"   └─ Entities: {len(synapse.data_entities)}\n"
            f"   └─ Total Size: {total_size:,} bytes ({total_size/1024/1024:.2f} MB)\n"
            f"   └─ Duration: {duration:.3f}s"
        )

        return synapse

    async def get_data_entity_bucket_blacklist(
        self, synapse: GetDataEntityBucket
    ) -> typing.Tuple[bool, str]:
        return self.default_blacklist(synapse)

    async def get_data_entity_bucket_priority(
        self, synapse: GetDataEntityBucket
    ) -> float:
        return self.default_priority(synapse)

    async def loop_poll_on_demand_active_jobs(
        self, synapse: OnDemandRequest, reraise_instead_of_return_empty: bool = False
    ) -> OnDemandRequest:
        """
        Handle on-demand data requests from validators.
        Uses enhanced scraper for X data while maintaining protocol compatibility.
        """
        if hasattr(synapse, "dendrite") and hasattr(synapse.dendrite, "hotkey"):
            bt.logging.info(f"Got on-demand request from {synapse.dendrite.hotkey}")

        try:
            # Create date range with utility function
            start_dt = (
                utils.parse_iso_date(synapse.start_date)
                if synapse.start_date
                else dt.datetime.now(dt.timezone.utc) - dt.timedelta(days=1)
            )
            end_dt = (
                utils.parse_iso_date(synapse.end_date)
                if synapse.end_date
                else dt.datetime.now(dt.timezone.utc)
            )

            # Fallback to default dates if parsing failed
            if start_dt is None:
                start_dt = dt.datetime.now(dt.timezone.utc) - dt.timedelta(days=1)
            if end_dt is None:
                end_dt = dt.datetime.now(dt.timezone.utc)

            bt.logging.info(f"Date range: {start_dt} to {end_dt}")

            # For X source, use the standard scraper with on_demand_scrape
            if synapse.source == DataSource.X:
                # Initialize the standard scraper (now includes low-engagement posts)
                scraper = ApiDojoTwitterScraper()
                data_entities = await scraper.on_demand_scrape(
                    usernames=synapse.usernames,
                    keywords=synapse.keywords,
                    url=synapse.url,
                    keyword_mode=synapse.keyword_mode,
                    start_datetime=start_dt,
                    end_datetime=end_dt,
                    limit=synapse.limit,
                )

                # Update response with data entities (already includes all enhanced fields)
                synapse.data = (
                    data_entities[: synapse.limit] if synapse.limit else data_entities
                )

            elif synapse.source == DataSource.REDDIT:
                # Use RedditJsonScraper (no API keys required)
                bt.logging.info("Using RedditJsonScraper (no API keys)")
                scraper = RedditJsonScraper()

                if not scraper:
                    bt.logging.error(
                        f"No scraper available for ID: {ScraperId.REDDIT_JSON}"
                    )
                    synapse.data = []
                    return synapse

                data = await scraper.on_demand_scrape(
                    usernames=synapse.usernames,
                    subreddit=synapse.keywords[0] if synapse.keywords else None,
                    keywords=(
                        synapse.keywords[1:] if len(synapse.keywords) > 1 else None
                    ),
                    keyword_mode=synapse.keyword_mode,
                    start_datetime=start_dt,
                    end_datetime=end_dt,
                    limit=synapse.limit,
                )
                synapse.data = data[: synapse.limit] if synapse.limit else data

            synapse.version = constants.PROTOCOL_VERSION

            bt.logging.success(
                f"Returning {len(synapse.data)} items to {synapse.dendrite.hotkey}"
            )

        except Exception as e:
            bt.logging.error(f"Error in on-demand request: {str(e)}")
            bt.logging.debug(traceback.format_exc())

            if reraise_instead_of_return_empty:
                raise

            synapse.data = []

        return synapse

    async def get_contents_by_buckets(
        self, synapse: GetContentsByBuckets
    ) -> GetContentsByBuckets:
        """Used to bulk expose raw contents for all entities within the requested buckets to validators for user queries."""
        request_time = dt.datetime.now(dt.timezone.utc)
        request_start = time.time()
        
        bt.logging.info(
            f"📥 [{request_time.strftime('%Y-%m-%d %H:%M:%S UTC')}] GetContentsByBuckets request:\n"
            f"   └─ Validator: {synapse.dendrite.hotkey}\n"
            f"   └─ Bucket Count: {len(synapse.data_entity_bucket_ids)}\n"
            f"   └─ Bucket IDs: {[str(bid) for bid in synapse.data_entity_bucket_ids[:3]]}{'...' if len(synapse.data_entity_bucket_ids) > 3 else ''}"
        )

        # Check that the maximum number of buckets to be requested at once is respected.
        if len(synapse.data_entity_bucket_ids) > constants.BULK_BUCKETS_COUNT_LIMIT:
            bt.logging.warning(
                f"❌ [{request_time.strftime('%Y-%m-%d %H:%M:%S UTC')}] Rejecting GetContentsByBuckets:\n"
                f"   └─ Validator: {synapse.dendrite.hotkey} @ {synapse.dendrite.ip}\n"
                f"   └─ Requested: {len(synapse.data_entity_bucket_ids)} buckets\n"
                f"   └─ Limit: {constants.BULK_BUCKETS_COUNT_LIMIT}\n"
                f"   └─ Reason: Over limit"
            )
            return synapse

        # Get a dict of all the contents by DataEntityBucketId for the requested Buckets.
        buckets_to_contents = self.storage.list_contents_in_data_entity_buckets(
            synapse.data_entity_bucket_ids
        )
        synapse.bucket_ids_to_contents = [
            (k, v) for k, v in buckets_to_contents.items()
        ]
        synapse.version = constants.PROTOCOL_VERSION

        duration = time.time() - request_start
        response_time = dt.datetime.now(dt.timezone.utc)
        total_entities = sum(len(contents) for (_, contents) in synapse.bucket_ids_to_contents)
        total_size = sum(sum(c.content_size_bytes for c in contents) for (_, contents) in synapse.bucket_ids_to_contents)
        
        bt.logging.success(
            f"📤 [{response_time.strftime('%Y-%m-%d %H:%M:%S UTC')}] Returning bulk contents:\n"
            f"   └─ Validator: {synapse.dendrite.hotkey}\n"
            f"   └─ Buckets: {len(synapse.bucket_ids_to_contents)}\n"
            f"   └─ Total Entities: {total_entities:,}\n"
            f"   └─ Total Size: {total_size:,} bytes ({total_size/1024/1024:.2f} MB)\n"
            f"   └─ Duration: {duration:.3f}s"
        )

        return synapse

    async def get_contents_by_buckets_blacklist(
        self, synapse: GetContentsByBuckets
    ) -> typing.Tuple[bool, str]:
        return self.default_blacklist(synapse)

    async def get_contents_by_buckets_priority(
        self, synapse: GetContentsByBuckets
    ) -> float:
        return self.default_priority(synapse)

    def default_blacklist(self, synapse: bt.Synapse) -> typing.Tuple[bool, str]:
        """The default blacklist that only allows requests from validators."""
        hotkey = synapse.dendrite.hotkey
        ip = synapse.dendrite.ip
        synapse_type = type(synapse)

        if hotkey not in self.metagraph.hotkeys:
            # Ignore requests from unrecognized entities.
            return (
                True,
                f"Unrecognized hotkey {hotkey} at {ip}",
            )

        uid = self.metagraph.hotkeys.index(hotkey)

        if not utils.is_validator(uid, self.metagraph, self.vpermit_rao_limit):
            return (
                True,
                f"Hotkey {hotkey} at {ip} is not a validator",
            )

        with self.request_lock:
            # Check if we need to clear the request limit counters.
            if (
                dt.datetime.now() - self.last_cleared_request_limits
            ) >= constants.MIN_EVALUATION_PERIOD:
                bt.logging.trace(
                    f"Clearing request limit counters by hotkey after an eval period: {constants.MIN_EVALUATION_PERIOD}."
                )
                for request_type in self.requests_by_type_by_hotkey:
                    self.requests_by_type_by_hotkey[request_type] = defaultdict(
                        lambda: 0
                    )
                self.last_cleared_request_limits = dt.datetime.now()

            # Record request.
            self.requests_by_type_by_hotkey[synapse_type][hotkey] += 1

            # Safety check for unmapped request types although unrecognized request types are handled earlier.
            if synapse_type not in REQUEST_LIMIT_BY_TYPE_PER_PERIOD:
                return (
                    True,
                    f"Hotkey {hotkey} at {ip} sent request for unmapped type: {synapse_type.__name__}.",
                )

            # Allow 2x the limit per period to account for restarts.
            if (
                self.requests_by_type_by_hotkey[synapse_type][hotkey]
                > 2 * REQUEST_LIMIT_BY_TYPE_PER_PERIOD[synapse_type]
            ):
                return (
                    True,
                    f"Hotkey {hotkey} at {ip} over eval period request limit for {synapse_type.__name__}.",
                )

        return False, ""

    def default_priority(self, synapse: bt.Synapse) -> float:
        """The default priority that prioritizes by validator stake."""
        caller_uid = self.metagraph.hotkeys.index(synapse.dendrite.hotkey)
        priority = float(self.metagraph.S[caller_uid])
        bt.logging.trace(
            f"Prioritizing {synapse.dendrite.hotkey} with value: {priority}.",
        )
        return priority

    def get_config_for_test(self) -> bt.config:
        return self.config

    def sync(self):
        """
        Wrapper for synchronizing the state of the network for the given miner.
        """
        sync_time = dt.datetime.now(dt.timezone.utc)
        bt.logging.info(
            f"🔄 [{sync_time.strftime('%Y-%m-%d %H:%M:%S UTC')}] Starting network sync..."
        )
        
        # Ensure miner hotkey is still registered on the network.
        self.check_registered()

        self.resync_metagraph()
        
        bt.logging.success(
            f"✅ [{dt.datetime.now(dt.timezone.utc).strftime('%Y-%m-%d %H:%M:%S UTC')}] Network sync completed"
        )

    def check_registered(self):
        # --- Check for registration.
        if not self.subtensor.is_hotkey_registered(
            netuid=self.config.netuid,
            hotkey_ss58=self.wallet.hotkey.ss58_address,
        ):
            bt.logging.error(
                f"Wallet: {self.wallet} is not registered on netuid {self.config.netuid}."
                f" Please register the hotkey using `btcli subnets register` before trying again."
            )
            sys.exit(1)


# This is the main function, which runs the miner.
if __name__ == "__main__":
    with Miner() as miner:
        while True:
            time.sleep(60)
