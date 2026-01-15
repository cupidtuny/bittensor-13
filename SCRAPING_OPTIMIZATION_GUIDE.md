# 🔍 Scraping Optimization Guide for High Score

## Understanding Scraping in Data Universe

**Scraping = Your Score Engine** 🚀

The data you scrape from X (Twitter) and Reddit is what earns you rewards. Here's how:

```
Scrape Data → Store in Database → Validators Check Quality → Earn Score
```

---

## 🎯 Key Principles for High-Score Scraping

### 1. **Focus on FRESH Data** (Most Important!)

```python
Data Age        Score Impact
─────────────────────────────
0-24 hours      100% ✅
24-48 hours     95%  ✅
2-7 days        80%  ⚠️
7-14 days       60%  ⚠️
14-30 days      40%  ❌
> 30 days       0%   ❌ (deleted automatically)
```

**Strategy**: Scrape recent data (last 2-48 hours) repeatedly rather than old data once.

### 2. **Quality Over Quantity**

```
❌ BAD:  10,000 posts, 50% fail validation → Credibility tanks
✅ GOOD: 1,000 posts, 99% pass validation → Credibility rises
```

**Your score = Raw Score × (Credibility ^ 2.5)**

At 0.5 credibility, you only get 18% of your raw score!

### 3. **Match Dynamic Desirability**

The network has "jobs" requesting specific data:
- Certain hashtags/keywords
- Specific subreddits
- Recent time periods
- Particular accounts

**Matching jobs = MUCH higher score multiplier**

---

## 📋 Optimized Scraping Configuration

### Current vs Optimized

| Setting | Current | Optimized | Why? |
|---------|---------|-----------|------|
| **X Frequency** | 300s (5 min) | 600s (10 min) | Avoid rate limits, better quality |
| **X Data Age** | Default | 120 min (2 hours) | Focus on fresh data (higher score) |
| **X Volume** | 75 posts | 100 posts | More data per scrape |
| **Reddit Frequency** | 10s | 300s (5 min) | Too frequent causes duplicates |
| **Reddit Data Age** | Default | 120 min | Focus on fresh data |
| **Reddit Volume** | 100 posts | 150 posts | More data per scrape |

### Configuration Breakdown

#### **X (Twitter) Scraper**

```json
{
    "scraper_id": "X.apidojo",
    "cadence_seconds": 600,  // Every 10 minutes
    "labels_to_scrape": [
        {
            "label_choices": [
                "#bitcoin",      // High demand
                "#bittensor",    // Subnet specific
                "#btc",
                "#cryptocurrency",
                "#crypto",
                "#tao",          // Bittensor related
                "#AI",           // Trending topics
                "#blockchain",
                "#web3"
            ],
            "max_age_hint_minutes": 120,  // Last 2 hours (fresh!)
            "max_data_entities": 100
        }
    ]
}
```

**Why these changes?**
- ✅ 10-minute cadence balances freshness with rate limits
- ✅ 2-hour age window = mostly 95-100% score data
- ✅ 100 posts = good volume without overwhelming storage
- ✅ Diverse hashtags = match more dynamic desirability jobs

#### **Reddit Scraper**

```json
{
    "scraper_id": "Reddit.json",
    "cadence_seconds": 300,  // Every 5 minutes
    "labels_to_scrape": [
        {
            "label_choices": [
                "r/bittensor_",
                "r/Bittensor_",
                "r/bitcoin",
                "r/cryptocurrency"
            ],
            "max_age_hint_minutes": 120,  // Last 2 hours
            "max_data_entities": 150
        }
    ]
}
```

**Why these changes?**
- ✅ 5-minute cadence (was 10 seconds - way too frequent!)
- ✅ 2-hour age = fresh, high-scoring data
- ✅ 150 posts = maximize data collection
- ✅ Focus on high-value subreddits

---

## 🚀 Phase-Based Scraping Strategy

### **Phase 1: Building Credibility (Week 1-2)**

**Goal**: Prove data quality, build credibility to 0.7+

**Recommended Config**:
```json
{
    "X.apidojo": {
        "cadence_seconds": 900,           // Every 15 min (conservative)
        "max_age_hint_minutes": 60,       // Last 1 hour only (ultra-fresh)
        "max_data_entities": 50           // Smaller batches (easier to validate)
    },
    "Reddit.json": {
        "cadence_seconds": 600,           // Every 10 min
        "max_age_hint_minutes": 60,       // Last 1 hour only
        "max_data_entities": 75
    }
}
```

**Focus**: 
- Scrape only the freshest data
- Smaller volumes to ensure 100% quality
- Popular posts (easier to validate)

### **Phase 2: Scaling Up (Week 3-4)**

**Goal**: Increase volume while maintaining credibility

**Use the optimized config** (scraping_config_optimized.json)

**Focus**:
- Increase volume to 100-150 posts per scrape
- Expand to 2-hour age window
- Add more diverse labels/subreddits

### **Phase 3: Maximizing (Week 5+)**

**Goal**: Maximum data collection with maintained quality

**Advanced Config**:
```json
{
    "X.apidojo": {
        "cadence_seconds": 600,
        "max_age_hint_minutes": 180,      // 3 hours
        "max_data_entities": 150          // Maximum volume
    },
    "Reddit.json": {
        "cadence_seconds": 300,
        "max_age_hint_minutes": 180,
        "max_data_entities": 200
    }
}
```

---

## 💡 Pro Tips for Scraping Success

### 1. **Hashtag Selection Strategy**

**High Priority** (scrape these frequently):
```
#bitcoin, #bittensor, #cryptocurrency, #crypto, #btc, #tao
```

**Why**: 
- High demand from validators
- Lots of activity = fresh data
- Core to subnet focus

**Medium Priority**:
```
#AI, #blockchain, #web3, #defi, #ethereum
```

**Why**:
- Trending topics
- Good data volume
- Match dynamic desirability jobs

**Low Priority**:
```
Obscure hashtags, low-activity topics
```

**Why**: Hard to get fresh data, may not match jobs

### 2. **Subreddit Selection Strategy**

**Must-Have** (high value):
```
r/bittensor_, r/Bittensor_, r/bitcoin, r/cryptocurrency
```

**Good to Have**:
```
r/wallstreetbets, r/cryptomarkets, r/btc, r/ethtrader
```

**Consider Adding** (if you have capacity):
```
r/technology, r/futurology, r/artificial, r/MachineLearning
```

### 3. **Timing Optimization**

**Best Times to Scrape** (UTC):
```
12:00-18:00 UTC  // Peak US hours
00:00-04:00 UTC  // Peak Asia hours
08:00-12:00 UTC  // Peak Europe hours
```

**Why**: More activity = more fresh content = higher scores

### 4. **Volume vs Quality Balance**

```python
# Calculate your safe scraping volume

hourly_scrapes = 3600 / cadence_seconds
daily_posts = hourly_scrapes * 24 * max_data_entities

# Example:
# X: 3600/600 * 24 * 100 = 14,400 posts/day
# Reddit: 3600/300 * 24 * 150 = 43,200 posts/day
# Total: ~57,600 posts/day

# At 30-day retention:
# Max dataset: 57,600 * 30 = 1,728,000 posts
# Storage needed: ~500 GB (with full content)
```

**Recommendation**: Start with 20-30K posts/day, scale to 50-60K as database grows.

---

## 🔧 How to Apply Optimized Config

### Option 1: Replace Current Config (Recommended)

```bash
# Backup current config
cp scraping/config/scraping_config.json scraping/config/scraping_config.backup.json

# Replace with optimized version
cp scraping/config/scraping_config_optimized.json scraping/config/scraping_config.json

# Restart miner
pm2 restart miner
```

### Option 2: Use Custom Config File

```bash
# Use the optimized config
pm2 start python --name miner -- ./neurons/miner.py \
  --wallet.name your-wallet \
  --wallet.hotkey your-hotkey \
  --use_uploader=True \
  --gravity=True \
  --neuron.scraping_config_file scraping/config/scraping_config_optimized.json
```

### Option 3: Gradual Transition (Conservative)

**Week 1**: Use your current config
**Week 2**: Switch to optimized config
**Week 3**: Monitor and adjust based on performance

---

## 📊 Monitoring Your Scraping Performance

### What to Watch in Logs

**Good Signs** ✅:
```
Successfully scraped 98 entities from X
Successfully scraped 142 entities from Reddit
📊 Data Status: 15,000 buckets  (growing)
```

**Warning Signs** ⚠️:
```
Failed to scrape from X: Rate limited
Scraped 0 entities (source may be down)
📊 Data Status: 100 buckets  (too low!)
Duplicate entities found (scraping too frequently)
```

### Key Metrics to Track

1. **Scraping Success Rate**
   - Target: >95% successful scrapes
   - Check: Look for "Successfully scraped" messages

2. **Data Freshness**
   - Target: Average data age <6 hours
   - Check: Database should be constantly refreshing

3. **Bucket Count Growth**
   - Target: +500-1000 buckets/day in Phase 1
   - Target: +2000-5000 buckets/day in Phase 3
   - Check: "Data Status" messages

4. **Validation Success Rate**
   - Target: >95% data passes validation
   - Check: Credibility should stay above 0.7

---

## ⚠️ Common Scraping Mistakes

### ❌ **Mistake 1: Scraping Too Frequently**

```json
"cadence_seconds": 10  // Every 10 seconds - TOO FAST!
```

**Problem**: 
- Gets same posts repeatedly (duplicates)
- May hit rate limits
- Wastes resources

**Solution**: Use 5-10 minute cadence for most scrapers

### ❌ **Mistake 2: Scraping Old Data**

```json
"max_age_hint_minutes": 43200  // 30 days - TOO OLD!
```

**Problem**:
- Old data scores very low (40% at 2 weeks, 0% at 30 days)
- Wasted scraping effort

**Solution**: Focus on last 2-4 hours (120-240 minutes)

### ❌ **Mistake 3: Too Many Labels**

```json
"label_choices": [50+ different hashtags]  // TOO MANY!
```

**Problem**:
- Dilutes scraping focus
- May scrape low-value topics
- Harder to match dynamic desirability jobs

**Solution**: Focus on 10-15 high-value labels

### ❌ **Mistake 4: Not Enough Volume**

```json
"max_data_entities": 10  // TOO SMALL!
```

**Problem**:
- Not enough data to compete
- Low base score

**Solution**: Aim for 75-150 entities per scrape

---

## 🎯 Quick Start Checklist

- [ ] Backup current scraping_config.json
- [ ] Copy optimized config to scraping_config.json
- [ ] Verify .env has API credentials (if using paid scrapers)
- [ ] Restart miner with optimized settings
- [ ] Monitor logs for first 24 hours
- [ ] Check "Data Status" bucket count is growing
- [ ] Verify no rate limit errors
- [ ] Confirm credibility stays above 0.7
- [ ] Adjust config based on performance

---

## 📈 Expected Results

### Week 1 (Building Phase)
- **Daily Scrapes**: ~20,000 posts
- **Bucket Count**: 5,000-10,000
- **Credibility**: 0.5 → 0.7
- **Base Score**: 200-500M

### Week 2-3 (Scaling Phase)
- **Daily Scrapes**: ~40,000 posts
- **Bucket Count**: 20,000-40,000
- **Credibility**: 0.7 → 0.85
- **Base Score**: 1-2B

### Week 4+ (Maximizing Phase)
- **Daily Scrapes**: ~60,000 posts
- **Bucket Count**: 60,000+
- **Credibility**: 0.85 → 0.95
- **Base Score**: 3-5B

---

## 🔄 Dynamic Adjustment Strategy

The network's "desirability" changes over time. To maximize score:

### Weekly Review
1. Check dynamic desirability updates in logs
2. Identify new high-value hashtags/subreddits
3. Adjust label_choices to match
4. Remove low-performing labels

### How to Check Dynamic Desirability
```bash
# Look for these log messages:
"Current dynamic desirability jobs: X active"
"New desirable data list has been written to total.json"

# The total.json file shows current high-value targets
cat total.json | jq '.jobs[] | {source, label, weight}'
```

### Adaptive Scraping Example
```json
// If total.json shows high demand for #AI:
{
    "label_choices": [
        "#AI",           // Add this
        "#bitcoin",      // Keep high-value
        "#bittensor"     // Keep subnet-specific
    ]
}
```

---

## 🎓 Advanced: Building Custom Scrapers

If you want to go beyond the default scrapers:

### When to Build Custom Scrapers
- ✅ You have access to data sources others don't
- ✅ You want to scrape niche topics with high desirability
- ✅ You want to avoid API costs (free scrapers)
- ✅ You want more control over data quality

### What Makes a Good Custom Scraper
1. **Fast**: <30 seconds per scrape
2. **Reliable**: >95% uptime
3. **Fresh**: Can filter by recent dates
4. **Quality**: Returns complete, accurate data
5. **Unique**: Scrapes data others don't have

---

## 💰 Cost Optimization

### Using Free Scrapers (Recommended for Beginners)

**Reddit.json**: ✅ 100% FREE
- No API keys needed
- Uses public Reddit JSON endpoints
- Good data quality
- Recommended for starting

**X.apidojo**: ❌ PAID (via Apify)
- Costs money per scrape
- But: Better data quality
- Higher validation success rate

### Cost-Effective Strategy

**Phase 1 (Week 1-2)**: Free only
```json
{
    "scraper_configs": [
        {
            "scraper_id": "Reddit.json",
            // Only use free Reddit scraper
        }
    ]
}
```

**Phase 2 (Week 3+)**: Add paid if ROI is positive
- Calculate: Monthly rewards > Scraping costs
- If yes: Add X.apidojo
- If no: Optimize Reddit scraping first

---

## Summary: Your Scraping Success Formula

```
🎯 Fresh Data (last 2 hours)
   + 
📊 High Volume (100-150 posts/scrape)
   +
🎲 Smart Label Selection (match desirability)
   +
⚡ Right Frequency (5-10 min cadence)
   +
✅ Quality Focus (>95% validation)
   =
💰 HIGH SCORE!
```

---

**Start with the optimized config, monitor your results, and adjust weekly based on performance!** 🚀
