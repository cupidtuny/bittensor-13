# 🚀 Quick Start Guide - Optimized Miner

## What Changed?

Your miner has been optimized to maximize your score through:
1. **Faster S3 Boost** - 10 min start instead of 30 min, 90 min cycles instead of 2 hours
2. **Better Job Matching** - 15 min desirability updates instead of 20 min
3. **OnDemand Optimization** - Performance tracking and warnings
4. **Automatic Cleanup** - Removes old data (>30 days = 0 score)
5. **Better Monitoring** - See exactly how you're performing

---

## 🎯 How to Get High Score

### Phase 1: Build Trust (Week 1-2)
**Goal**: Credibility 0.0 → 0.7+

```bash
# Start your miner with optimal settings
python -m neurons.miner \
  --netuid 13 \
  --wallet.name your_wallet \
  --wallet.hotkey your_hotkey \
  --use_uploader=True \
  --gravity=True
```

**What to Watch**:
- ✅ S3 uploads starting within 10 minutes
- ✅ OnDemand jobs completing in <60 seconds
- ✅ No validation failures

**Focus On**:
- Quality over quantity
- Recent data (last 24-48 hours)
- Complete, accurate metadata

---

### Phase 2: Scale Up (Week 3-4)
**Goal**: Credibility 0.7 → 0.9, Score 500M → 2B

**What to Watch**:
```
📊 Data Status: 5,000+ buckets    ✅ Good
💾 Database size: <50 GB          ✅ Good
💰 OnDemand reward: 100M+         ✅ Good
✅ S3 upload cycle completed      ✅ Every 90 min
```

**Focus On**:
- Increase scraping volume
- Maintain 100% validation rate
- Fast OnDemand responses (<30s)
- Match dynamic desirability jobs

---

### Phase 3: Maximize (Week 5+)
**Goal**: Top 20 miner, Score 4B+

**What to Watch**:
```
Position: 15/256                  🎯 Target: Top 20
Relative Incentive: 0.0050        🎯 Target: 0.005+
📊 Data Status: 50,000+ buckets
💰 OnDemand reward: 180M+
S3 boost: 180M+
```

---

## 📊 Understanding Your Logs

### Good Signs ✅
```
✅ S3 upload cycle completed at 2026-01-15 10:30:00
✅ OnDemand job abc123 completed in 28.5s total
💰 Estimated OnDemand reward: 190,000,000 (speed: 0.95, volume: 1.00)
📊 Data Status: 25,000 buckets, 150.50 MB index size
🧹 Cleaned up 500 old data entities (>30 days)
```

### Warning Signs ⚠️
```
⚠️ S3 uploader disabled - you're missing up to 200M score boost!
⚠️ Slow scrape time (45.2s) - will reduce speed multiplier!
⚠️ Low volume (35.0%) - will reduce volume multiplier!
⚠️ Database approaching size limit!
⚠️ Low bucket count - consider scraping more data!
```

### What They Mean

**S3 Upload Warnings**
- **Problem**: Not uploading to S3 = Missing 200M boost
- **Fix**: Ensure `--use_uploader=True` flag is set

**Slow Scrape Time**
- **Problem**: Taking >30 seconds on OnDemand jobs = Low speed multiplier
- **Fix**: Optimize scraper, pre-cache data, or upgrade hardware

**Low Volume**
- **Problem**: Returning <50% of requested data = Low volume multiplier
- **Fix**: Scrape more data, focus on sources requested

**Database Size**
- **Problem**: Approaching limit = May lose new data
- **Fix**: Increase `--neuron.max_database_size_gb_hint 250` (or higher)

**Low Bucket Count**
- **Problem**: <100 buckets = Too little data
- **Fix**: Increase scraping frequency or add more sources

---

## 🔍 Monitoring Commands

### Check Miner Status
```bash
# Watch logs in real-time
tail -f ~/.pm2/logs/miner-out.log | grep -E "(✅|⚠️|💰|📊|💾)"

# Check for errors
tail -f ~/.pm2/logs/miner-error.log

# See your position
# Look for "Position: X/Y" in logs
```

### Key Metrics to Track Daily

1. **Position & Incentive**
   - Target: Top 30 within 1 month
   - Check: Every status log

2. **S3 Upload Success**
   - Target: Every 90 minutes
   - Check: Look for "S3 upload cycle completed"

3. **OnDemand Performance**
   - Target: <30s response time, 100% volume
   - Check: Look for "Estimated OnDemand reward"

4. **Database Health**
   - Target: <80% of max size, 10,000+ buckets
   - Check: Look for "Data Status" and "Database size"

5. **Cleanup Activity**
   - Target: Running daily
   - Check: Look for "Cleaned up X old data entities"

---

## 🎯 Score Optimization Checklist

### Daily
- [ ] Check position hasn't dropped
- [ ] Verify S3 uploads are completing
- [ ] Review OnDemand performance metrics
- [ ] Check for any warning messages

### Weekly
- [ ] Review average OnDemand reward (target: 150M+)
- [ ] Check database size trend
- [ ] Verify credibility is stable (target: 0.85+)
- [ ] Update scraping config based on dynamic desirability

### Monthly
- [ ] Analyze position trend
- [ ] Review score components breakdown
- [ ] Optimize slow scrapers
- [ ] Consider hardware upgrades if needed

---

## 💡 Pro Tips

### 1. Speed Multiplier Optimization
```python
Time           Speed Multiplier
< 30s          1.00  ✅ Excellent
30-60s         0.75  ✅ Good
60-90s         0.50  ⚠️  Okay
90-120s        0.25  ❌ Poor
> 120s         0.10  ❌ Very Poor
```
**Tip**: Aim for <30 seconds on every OnDemand job

### 2. Volume Multiplier Optimization
```python
Volume         Volume Multiplier
100%           1.00  ✅ Perfect
75-99%         0.75+ ✅ Good
50-74%         0.50+ ⚠️  Okay
< 50%          <0.50 ❌ Poor
```
**Tip**: Always try to return full requested limit

### 3. S3 Boost Maximization
- Upload quality data (not duplicates)
- Match job parameters exactly (100% job match rate required)
- Use correct filename format: `data_{YYYYMMDD_HHMMSS}_{count}_{16hex}.parquet`
- Never upload empty files (instant credibility penalty)

### 4. Credibility Protection
```python
Credibility    Score Impact
1.00           100%  ✅
0.90           ~73%  ✅
0.80           ~57%  ⚠️
0.70           ~42%  ⚠️
0.50           ~18%  ❌
```
**Tip**: One bad validation at 0.9 credibility hurts more than 10 good validations help

---

## 🐛 Troubleshooting

### Miner Not Starting
```bash
# Check if all dependencies are installed
pip install -r requirements.txt

# Check logs
tail -100 ~/.pm2/logs/miner-error.log
```

### S3 Uploads Failing
```bash
# Check S3 credentials
# Verify --s3_auth_url is correct
# Look for "S3 upload error" in logs
```

### Low Score Despite Good Data
```bash
# Check credibility (should be >0.7)
# Check if --gravity=True is enabled
# Verify OnDemand thread is running
# Check S3 uploader is enabled
```

### Database Growing Too Fast
```bash
# Wait for automatic cleanup (runs daily)
# Or manually reduce max_age_hint_hours in scraping config
# Cleanup removes data >30 days old automatically
```

---

## 📞 Support

If you encounter issues:
1. Check logs for specific error messages
2. Review warning messages (⚠️) - they tell you what to fix
3. Verify all threads are running (look for ✅ messages on startup)
4. Ensure configuration flags are correct

---

## 🎉 Success Metrics

You're doing well if you see:
- ✅ Position improving week over week
- ✅ S3 uploads completing every 90 minutes
- ✅ OnDemand rewards averaging 150M+
- ✅ Credibility stable at 0.85+
- ✅ No warning messages in logs
- ✅ Database size stable and healthy

**Target**: Top 30 miner within 1 month, Top 20 within 2 months

---

**Good luck maximizing your score!** 🚀
