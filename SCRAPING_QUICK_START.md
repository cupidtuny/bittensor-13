# 🚀 Scraping Quick Start - Get High Score Fast!

## TL;DR - Just Do This

```bash
# 1. Backup your current config
cp scraping/config/scraping_config.json scraping/config/scraping_config.backup.json

# 2. Use the optimized config
cp scraping/config/scraping_config_optimized.json scraping/config/scraping_config.json

# 3. Restart your miner
pm2 restart miner

# 4. Watch the logs
pm2 logs miner --lines 100
```

That's it! You're now scraping optimally. ✅

---

## What Just Happened?

### Before (Your Old Config)
```
X Scraper:     Every 5 minutes, 75 posts, all time ranges
Reddit Scraper: Every 10 seconds, 100 posts, all time ranges
```

**Problem**: 
- Reddit scraping too fast → duplicates
- Not focusing on fresh data → low scores
- Missing high-value targets

### After (Optimized Config)
```
X Scraper:     Every 10 minutes, 100 posts, last 2 hours
Reddit Scraper: Every 5 minutes, 150 posts, last 2 hours
```

**Benefits**:
- ✅ Focus on fresh data (higher scores)
- ✅ No duplicates (better quality)
- ✅ More volume (more data)
- ✅ Better labels (match demand)

---

## Simple Explanation: How Scraping = Score

```
┌─────────────────────────────────────────────────────────┐
│ 1. SCRAPE DATA                                          │
│    Your miner scrapes X posts and Reddit posts         │
│    ↓                                                    │
│ 2. STORE IN DATABASE                                    │
│    Posts stored with timestamps, labels, content       │
│    ↓                                                    │
│ 3. VALIDATOR CHECKS                                     │
│    Validators verify your data is real                 │
│    ↓                                                    │
│ 4. CALCULATE SCORE                                      │
│    Fresh + Valid + Desirable = HIGH SCORE              │
└─────────────────────────────────────────────────────────┘
```

---

## What Data Should You Scrape?

### ⭐⭐⭐ **Must Scrape** (Highest Value)
```
X Hashtags:
- #bitcoin
- #bittensor  
- #cryptocurrency
- #btc
- #tao

Reddit Subreddits:
- r/bittensor_
- r/Bittensor_
- r/bitcoin
- r/cryptocurrency
```

**Why**: These are core to the subnet and always in demand.

### ⭐⭐ **Should Scrape** (Good Value)
```
X Hashtags:
- #AI
- #blockchain
- #web3
- #ethereum
- #defi

Reddit Subreddits:
- r/wallstreetbets
- r/cryptomarkets
- r/ethtrader
```

**Why**: High activity, match dynamic desirability jobs often.

### ⭐ **Nice to Have** (Medium Value)
```
X Hashtags:
- #nft
- #metaverse
- #solana

Reddit Subreddits:
- r/solana
- r/polkadot
- r/monero
```

**Why**: Good volume, occasional high demand.

---

## Critical Rules for High Score

### Rule 1: FRESH DATA ONLY ⏰
```
Age             Score
0-2 hours       100% ✅
2-6 hours       95%  ✅
6-24 hours      85%  ⚠️
1-7 days        70%  ⚠️
7-30 days       40%  ❌
> 30 days       0%   ❌
```

**Action**: Always scrape recent data (last 2 hours is perfect!)

### Rule 2: QUALITY > QUANTITY 💎
```
Scenario A: 10,000 posts, 50% valid → Credibility 0.5 → Score × 0.18
Scenario B: 1,000 posts, 99% valid → Credibility 0.9 → Score × 0.73
```

**Winner**: Scenario B gets 4x the final score!

**Action**: Focus on high-quality posts that will pass validation.

### Rule 3: MATCH DEMAND 🎯
```
Network wants: #AI posts
You scrape:    #AI posts  → 3x score multiplier! ✅
You scrape:    #cats posts → 1x score (default) ❌
```

**Action**: Check dynamic desirability updates and adjust labels weekly.

---

## How to Monitor Your Scraping

### Good Signs in Logs ✅
```
Successfully scraped 98 entities from X
Successfully scraped 145 entities from Reddit  
📊 Data Status: 15,000 buckets, 150.50 MB index size
Current dynamic desirability jobs: 25 active
```

### Bad Signs in Logs ⚠️
```
Failed to scrape: Rate limited
Duplicate entities found
📊 Data Status: 100 buckets  (too low!)
No scraping activity in last hour
```

### What to Do if You See Problems

**Problem**: "Rate limited"
- **Fix**: Increase cadence_seconds (scrape less frequently)

**Problem**: "Duplicate entities"
- **Fix**: Increase cadence_seconds, focus on fresher data

**Problem**: "Low bucket count"
- **Fix**: Increase max_data_entities, scrape more labels

**Problem**: "Failed validation"
- **Fix**: Focus on smaller volume with higher quality

---

## Expected Timeline

### Week 1: Building Trust
```
Bucket Count: 0 → 10,000
Credibility:  0.0 → 0.6
Score:        0 → 300M
```
**What to do**: Let it run, don't change config yet

### Week 2: Gaining Momentum  
```
Bucket Count: 10,000 → 25,000
Credibility:  0.6 → 0.75
Score:        300M → 1B
```
**What to do**: Monitor logs, verify no errors

### Week 3: Scaling Up
```
Bucket Count: 25,000 → 50,000
Credibility:  0.75 → 0.85
Score:        1B → 2.5B
```
**What to do**: Consider increasing volume if storage allows

### Week 4+: Maximizing
```
Bucket Count: 50,000+
Credibility:  0.85 → 0.95
Score:        2.5B → 5B+
```
**What to do**: Fine-tune based on dynamic desirability

---

## FAQ

### Q: Do I need API keys to scrape?

**A**: Depends on the scraper:
- **Reddit.json**: ❌ NO (100% free!)
- **X.apidojo**: ✅ YES (via Apify, costs money)
- **Reddit.custom**: ✅ YES (free Reddit account)

**Recommendation**: Start with Reddit.json (free), add X.apidojo later if ROI is positive.

### Q: How much does scraping cost?

**A**: 
- **Free option**: Reddit.json only = $0/month
- **Paid option**: X.apidojo via Apify = ~$20-100/month depending on volume

**Calculate if it's worth it**:
```
Monthly rewards > Scraping costs = DO IT ✅
Monthly rewards < Scraping costs = Use free scrapers ❌
```

### Q: How often should I update my scraping config?

**A**:
- **Daily**: No changes (let it run)
- **Weekly**: Check dynamic desirability, adjust labels if needed
- **Monthly**: Review performance, optimize volumes

### Q: What if my database fills up?

**A**: The optimized miner now has automatic cleanup!
- Deletes data >30 days old (scores 0 anyway)
- Runs daily automatically
- Frees up space for fresh data

But if still filling up:
```bash
# Increase max size
--neuron.max_database_size_gb_hint 500  # (default is 250)
```

### Q: Can I scrape other sources besides X and Reddit?

**A**: Yes! The config also includes:
- YouTube (channel transcripts)
- You can build custom scrapers for other sources

But X and Reddit are the main focus for now.

### Q: How do I know if my scraping is working?

**A**: Check logs for:
```
✅ "Successfully scraped X entities"
✅ "Data Status: XXX buckets" (should be growing)
✅ No error messages
✅ Credibility > 0.7
```

---

## Troubleshooting

### Scraper Not Working
```bash
# Check logs
pm2 logs miner --lines 200 | grep -i error

# Common issues:
1. Missing API keys in .env file
2. Invalid scraper_id in config
3. Network/firewall blocking requests
```

### Low Scraping Volume
```bash
# Check config:
1. Is max_data_entities too small? (should be 100+)
2. Is cadence_seconds too large? (should be 300-600)
3. Are labels active? (use popular hashtags/subreddits)
```

### Getting Duplicates
```bash
# Fix:
1. Increase cadence_seconds (scrape less often)
2. Reduce max_age_hint_minutes (only fresh data)
3. Increase max_data_entities (get more variety)
```

---

## Quick Wins Checklist

- [ ] Use optimized scraping config
- [ ] Focus on fresh data (last 2 hours)
- [ ] Scrape high-value targets (#bitcoin, #bittensor, r/cryptocurrency)
- [ ] Let automatic cleanup handle old data
- [ ] Monitor logs daily for first week
- [ ] Check bucket count is growing
- [ ] Verify credibility stays above 0.7

---

## Remember: The Formula

```
✅ Fresh Data (< 2 hours old)
✅ High Quality (> 95% validation)  
✅ Good Volume (100-150 posts/scrape)
✅ Smart Labels (match demand)
✅ Right Frequency (5-10 min cadence)
───────────────────────────────────
= 🚀 HIGH SCORE!
```

---

**You're ready! Start scraping and watch your score climb!** 🎯📈
