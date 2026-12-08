// test.js — Node.js test runner for weather-chart pure functions
// Run: node test.js

// ---- Functions under test (copied verbatim from weather-chart.html) ----

const CAAG_STATE = {
  AL:'01',AZ:'02',AR:'03',CA:'04',CO:'05',CT:'06',DE:'07',FL:'08',GA:'09',
  ID:'10',IL:'11',IN:'12',IA:'13',KS:'14',KY:'15',LA:'16',ME:'17',MD:'18',
  MA:'19',MI:'20',MN:'21',MS:'22',MO:'23',MT:'24',NE:'25',NV:'26',NH:'27',
  NJ:'28',NM:'29',NY:'30',NC:'31',ND:'32',OH:'33',OK:'34',OR:'35',PA:'36',
  RI:'37',SC:'38',SD:'39',TN:'40',TX:'41',UT:'42',VT:'43',VA:'44',WA:'45',
  WV:'46',WI:'47',WY:'48'
};

function parseCdoClimDivId(loc) {
  const segment = loc.id.split(':').pop();
  let m = segment.match(/^([A-Z]{2})CD(\d+)$/i);
  if (m) { const sc = CAAG_STATE[m[1].toUpperCase()]; if (sc) return {caagId: sc + String(parseInt(m[2])).padStart(2,'0'), name: loc.name}; }
  m = segment.match(/^([A-Z]{2})(\d+)$/i);
  if (m) { const sc = CAAG_STATE[m[1].toUpperCase()]; if (sc) return {caagId: sc + String(parseInt(m[2])).padStart(2,'0'), name: loc.name}; }
  m = segment.match(/^(\d{4})$/); if (m) return {caagId: m[1], name: loc.name};
  m = segment.match(/^(\d{2})CD(\d+)$/i);
  if (m) {
    const fipsToCaag = {
      '01':'01','02':'50','04':'02','05':'03','06':'04','08':'05','09':'06','10':'07','12':'08','13':'09',
      '16':'10','17':'11','18':'12','19':'13','20':'14','21':'15','22':'16','23':'17','24':'18','25':'19',
      '26':'20','27':'21','28':'22','29':'23','30':'24','31':'25','32':'26','33':'27','34':'28','35':'29',
      '36':'30','37':'31','38':'32','39':'33','40':'34','41':'35','42':'36','44':'37','45':'38','46':'39',
      '47':'40','48':'41','49':'42','50':'43','51':'44','53':'45','54':'46','55':'47','56':'48'
    };
    const cs = fipsToCaag[m[1]];
    if (cs) return {caagId: cs + String(parseInt(m[2])).padStart(2,'0'), name: loc.name};
  }
  return null;
}

function _anomalyResult(annualVals, startYear, endYear) {
  const baseYrs = Object.keys(annualVals).map(Number).filter(y => y>=1991 && y<=2020);
  const basis   = baseYrs.length >= 10 ? baseYrs : Object.keys(annualVals).map(Number);
  const baseline = basis.reduce((a,y)=>a+annualVals[y],0)/basis.length;
  const result = {};
  for (let yr=startYear; yr<=endYear; yr++) {
    if (annualVals[yr]==null) continue;
    result[yr] = {val: annualVals[yr]-baseline, raw: annualVals[yr], baseline};
  }
  return result;
}

function processNClimDivData(nclimData, startYear, endYear, metric) {
  function val(obj, yr) { const v = obj?.[yr]; return (v != null && !isNaN(parseFloat(v))) ? parseFloat(v) : null; }
  if (metric === 'monthly_hilo') {
    const result = {};
    for (let yr=startYear; yr<=endYear; yr++) {
      const h = val(nclimData.tmax, yr);
      if (h != null) result[yr] = {hi: h, lo: val(nclimData.tmin, yr)};
    }
    return result;
  }
  if (metric === 'hdd' || metric === 'cdd') {
    const src = metric === 'hdd' ? nclimData.hdd : nclimData.cdd;
    if (!src) return {};
    const result = {};
    for (let yr=startYear; yr<=endYear; yr++) {
      const v = val(src, yr); if (v != null) result[yr] = {val: v};
    }
    return result;
  }
  const src = metric==='temp_anom' ? nclimData.tavg : nclimData.pcp;
  if (!src) return {};
  const annualVals = {};
  for (let yr=startYear; yr<=endYear; yr++) {
    const v = val(src, yr); if (v != null) annualVals[yr] = v;
  }
  return _anomalyResult(annualVals, startYear, endYear);
}

function processMonthlyData(monthly, startYear, endYear, metric) {
  const byYear = {};
  for (let i = 0; i < monthly.time.length; i++) {
    const yr = parseInt(monthly.time[i].slice(0,4));
    if (!byYear[yr]) byYear[yr] = {tmax:[],tmin:[],prcp:[]};
    if (monthly.tmax[i]!=null) byYear[yr].tmax.push(monthly.tmax[i]);
    if (monthly.tmin[i]!=null) byYear[yr].tmin.push(monthly.tmin[i]);
    if (monthly.prcp[i]!=null) byYear[yr].prcp.push(monthly.prcp[i]);
  }
  if (metric === 'hdd' || metric === 'cdd') {
    const result = {};
    for (let yr=startYear; yr<=endYear; yr++) {
      const d = byYear[yr]; if (!d) continue;
      let total = 0, months = 0;
      for (let mi=0; mi < monthly.time.length; mi++) {
        if (parseInt(monthly.time[mi].slice(0,4)) !== yr) continue;
        const hi = monthly.tmax[mi], lo = monthly.tmin[mi];
        if (hi == null || lo == null) continue;
        const tavg = (hi + lo) / 2;
        const mo = parseInt(monthly.time[mi].slice(5,7));
        const dim = new Date(yr, mo, 0).getDate();
        total += metric === 'hdd' ? Math.max(0, 65 - tavg) * dim : Math.max(0, tavg - 65) * dim;
        months++;
      }
      if (months >= 6) result[yr] = {val: Math.round(total)};
    }
    return result;
  }
  if (metric === 'monthly_hilo') {
    const result = {};
    for (let yr=startYear; yr<=endYear; yr++) {
      const d = byYear[yr];
      if (!d || d.tmax.length < 6) continue;
      result[yr] = {hi: d.tmax.reduce((a,b)=>a+b,0)/d.tmax.length, lo: d.tmin.length>=6 ? d.tmin.reduce((a,b)=>a+b,0)/d.tmin.length : null};
    }
    return result;
  }
  const annualVals = {};
  for (let yr=startYear; yr<=endYear; yr++) {
    const d = byYear[yr]; if (!d) continue;
    if (metric==='temp_anom' && d.tmax.length>=6)   annualVals[yr] = d.tmax.reduce((a,b)=>a+b,0)/d.tmax.length;
    if (metric==='precip_anom' && d.prcp.length>=6) annualVals[yr] = d.prcp.reduce((a,b)=>a+b,0);
  }
  return _anomalyResult(annualVals, startYear, endYear);
}

function processData(daily, startYear, endYear, metric, threshold) {
  const byYear = {};
  for (let y = startYear; y <= endYear; y++) byYear[y] = {total:0, count:0};
  for (let i = 0; i < daily.time.length; i++) {
    const yr = parseInt(daily.time[i].slice(0,4));
    if (!byYear[yr]) continue;
    const hi = daily.temperature_2m_max[i], lo = daily.temperature_2m_min[i];
    const pr = daily.precipitation_sum ? (daily.precipitation_sum[i] ?? 0) : null;
    const isTemp = metric !== 'precip_gte';
    if (isTemp && (hi == null || lo == null)) continue;
    if (!isTemp && pr == null) continue;
    byYear[yr].total++;
    let hit = false;
    if (metric === 'low_lte')   hit = lo <= threshold;
    if (metric === 'high_gte')  hit = hi >= threshold;
    if (metric === 'low_gte')   hit = lo >= threshold;
    if (metric === 'high_lte')  hit = hi <= threshold;
    if (metric === 'precip_gte') hit = pr >= threshold;
    if (hit) byYear[yr].count++;
  }
  const result = {};
  for (const y in byYear) {
    const {total, count} = byYear[y];
    result[y] = {total, count, val: total >= 300 ? count : null, pct: total >= 300 ? count/total*100 : null};
  }
  return result;
}

// ---- Test runner ----

let passed = 0, failed = 0;

function eq(a, b) {
  return JSON.stringify(a) === JSON.stringify(b);
}

function approx(a, b, tol=0.001) {
  return Math.abs(a - b) < tol;
}

function test(name, fn) {
  try {
    fn();
    console.log(`  ✓  ${name}`);
    passed++;
  } catch(e) {
    console.log(`  ✗  ${name}`);
    console.log(`     ${e.message}`);
    failed++;
  }
}

function assert(cond, msg) {
  if (!cond) throw new Error(msg || 'assertion failed');
}

// ---- parseCdoClimDivId ----

console.log('\nparseCdoClimDivId');

test('Format ILCD1 → 1101', () => {
  const r = parseCdoClimDivId({id:'CLIM_DIV:ILCD1', name:'Northern Illinois'});
  assert(r?.caagId === '1101', `got ${r?.caagId}`);
});

test('Format ILCD2 → 1102', () => {
  const r = parseCdoClimDivId({id:'CLIM_DIV:ILCD2', name:'Central Illinois'});
  assert(r?.caagId === '1102', `got ${r?.caagId}`);
});

test('Format IL01 → 1101', () => {
  const r = parseCdoClimDivId({id:'CLIM_DIV:IL01', name:'Northern Illinois'});
  assert(r?.caagId === '1101', `got ${r?.caagId}`);
});

test('Format 4-digit passthrough → 1102', () => {
  const r = parseCdoClimDivId({id:'CLIM_DIV:1102', name:'div'});
  assert(r?.caagId === '1102', `got ${r?.caagId}`);
});

test('Format FIPS 17CD2 → 1102 (Illinois Div 2)', () => {
  const r = parseCdoClimDivId({id:'CLIM_DIV:17CD2', name:'div'});
  assert(r?.caagId === '1102', `got ${r?.caagId}`);
});

test('Unknown format returns null', () => {
  const r = parseCdoClimDivId({id:'CLIM_DIV:XQ99', name:'div'});
  assert(r === null, `expected null, got ${JSON.stringify(r)}`);
});

test('Alaska (not in CAAG) returns null', () => {
  const r = parseCdoClimDivId({id:'CLIM_DIV:AKCD1', name:'div'});
  assert(r === null, `expected null, got ${JSON.stringify(r)}`);
});

// ---- _anomalyResult ----

console.log('\n_anomalyResult');

function makeAnnualVals(startYear, endYear, fn) {
  const v = {};
  for (let y=startYear; y<=endYear; y++) v[y] = fn(y);
  return v;
}

test('Baseline uses 1991–2020 when enough years', () => {
  const vals = makeAnnualVals(1980, 2023, y => 50 + (y - 2000) * 0.1);
  const r = _anomalyResult(vals, 1980, 2023);
  const baselineExpected = Array.from({length:30},(_,i)=>1991+i).reduce((a,y)=>a+vals[y],0)/30;
  assert(approx(r[2000].baseline, baselineExpected, 0.01), `baseline mismatch`);
});

test('Anomaly of a baseline-year value near zero', () => {
  const vals = makeAnnualVals(1991, 2020, () => 50);
  const r = _anomalyResult(vals, 1991, 2020);
  assert(approx(r[2000].val, 0), `expected ~0, got ${r[2000].val}`);
});

test('Falls back to all years when < 10 baseline years', () => {
  const vals = {2015:50, 2016:60};
  const r = _anomalyResult(vals, 2015, 2016);
  assert(approx(r[2015].baseline, 55), `expected 55, got ${r[2015].baseline}`);
});

// ---- processNClimDivData ----

console.log('\nprocessNClimDivData');

function makeYearObj(startYear, endYear, fn) {
  const o = {};
  for (let y=startYear; y<=endYear; y++) o[y] = fn(y);
  return o;
}

test('monthly_hilo returns hi/lo', () => {
  const data = {tmax: makeYearObj(2000,2005,()=>85), tmin: makeYearObj(2000,2005,()=>40)};
  const r = processNClimDivData(data, 2000, 2005, 'monthly_hilo');
  assert(r[2000].hi === 85 && r[2000].lo === 40, `got ${JSON.stringify(r[2000])}`);
});

test('temp_anom computes anomaly from tavg', () => {
  const tavg = makeYearObj(1991, 2022, y => y === 2022 ? 55 : 50);
  const r = processNClimDivData({tavg}, 1991, 2022, 'temp_anom');
  assert(r[2022].val > 0, `expected positive anomaly for warm year`);
  assert(approx(r[2000].val, 0, 0.01), `baseline year should be ~0`);
});

test('precip_anom computes anomaly from pcp', () => {
  const pcp = makeYearObj(1991, 2022, y => y === 2022 ? 60 : 40);
  const r = processNClimDivData({pcp}, 1991, 2022, 'precip_anom');
  assert(r[2022].val > 0, `expected positive precip anomaly`);
});

test('hdd returns raw values as {val}', () => {
  const hdd = makeYearObj(2000, 2005, y => 5000 + y - 2000);
  const r = processNClimDivData({hdd}, 2000, 2005, 'hdd');
  assert(r[2000].val === 5000, `got ${r[2000].val}`);
  assert(r[2003].val === 5003, `got ${r[2003].val}`);
});

test('cdd returns raw values as {val}', () => {
  const cdd = makeYearObj(2000, 2005, y => 1000 + y - 2000);
  const r = processNClimDivData({cdd}, 2000, 2005, 'cdd');
  assert(r[2002].val === 1002, `got ${r[2002].val}`);
});

test('hdd missing data returns empty', () => {
  const r = processNClimDivData({}, 2000, 2005, 'hdd');
  assert(Object.keys(r).length === 0, 'expected empty object');
});

test('string values parsed as float (CAAG raw=1 format)', () => {
  const hdd = makeYearObj(2000, 2003, () => '4800.0');
  const r = processNClimDivData({hdd}, 2000, 2003, 'hdd');
  assert(r[2001].val === 4800, `got ${r[2001].val}`);
});

// ---- processMonthlyData (GSOM) ----

console.log('\nprocessMonthlyData');

function makeGSOM(startYear, endYear, {tmax=50, tmin=30, prcp=3} = {}) {
  const time=[], tmaxA=[], tminA=[], prcpA=[];
  for (let y=startYear; y<=endYear; y++) {
    for (let m=1; m<=12; m++) {
      time.push(`${y}-${String(m).padStart(2,'0')}`);
      tmaxA.push(typeof tmax==='function'?tmax(y,m):tmax);
      tminA.push(typeof tmin==='function'?tmin(y,m):tmin);
      prcpA.push(typeof prcp==='function'?prcp(y,m):prcp);
    }
  }
  return {time, tmax:tmaxA, tmin:tminA, prcp:prcpA};
}

test('monthly_hilo returns annual avg high/low', () => {
  const m = makeGSOM(2000, 2005, {tmax:80, tmin:35});
  const r = processMonthlyData(m, 2000, 2005, 'monthly_hilo');
  assert(approx(r[2003].hi, 80) && approx(r[2003].lo, 35), `got ${JSON.stringify(r[2003])}`);
});

test('hdd computed from tmax/tmin (tavg=40 → 25 DD/day)', () => {
  // tmax=50, tmin=30 → tavg=40 → HDD/day = 65-40 = 25
  // Annual sum = sum over 12 months of 25 * days_in_month = 25 * 365 = 9125
  const m = makeGSOM(2001, 2001, {tmax:50, tmin:30});
  const r = processMonthlyData(m, 2001, 2001, 'hdd');
  assert(r[2001].val === 9125, `expected 9125, got ${r[2001].val}`);
});

test('cdd computed from tmax/tmin (tavg=75 → 10 DD/day)', () => {
  // tmax=85, tmin=65 → tavg=75 → CDD/day = 75-65 = 10
  // Annual sum = 10 * 365 = 3650
  const m = makeGSOM(2001, 2001, {tmax:85, tmin:65});
  const r = processMonthlyData(m, 2001, 2001, 'cdd');
  assert(r[2001].val === 3650, `expected 3650, got ${r[2001].val}`);
});

test('hdd zero when tavg above 65', () => {
  const m = makeGSOM(2001, 2001, {tmax:90, tmin:70});
  const r = processMonthlyData(m, 2001, 2001, 'hdd');
  assert(r[2001].val === 0, `expected 0, got ${r[2001].val}`);
});

test('hdd with < 6 months returns no entry for that year', () => {
  const time=[], tmaxA=[], tminA=[], prcpA=[];
  for (let mo=1; mo<=4; mo++) { time.push(`2001-${String(mo).padStart(2,'0')}`); tmaxA.push(50); tminA.push(30); prcpA.push(0); }
  const m = {time, tmax:tmaxA, tmin:tminA, prcp:prcpA};
  const r = processMonthlyData(m, 2001, 2001, 'hdd');
  assert(r[2001] === undefined, `expected undefined, got ${JSON.stringify(r[2001])}`);
});

test('temp_anom averages tmax per year', () => {
  const m = makeGSOM(1991, 2022, {tmax: (y) => y===2022 ? 90 : 70});
  const r = processMonthlyData(m, 1991, 2022, 'temp_anom');
  assert(r[2022].val > 0, 'warm year should have positive anomaly');
  assert(approx(r[2000].val, 0, 0.01), 'average year should be ~0');
});

test('precip_anom sums prcp per year', () => {
  const m = makeGSOM(1991, 2022, {prcp: (y) => y===2022 ? 10 : 3});
  const r = processMonthlyData(m, 1991, 2022, 'precip_anom');
  assert(r[2022].val > 0, 'wet year should have positive anomaly');
});

// ---- processData (daily threshold) ----

console.log('\nprocessData');

function makeDaily(year, days, hitFn) {
  const time=[], tmax=[], tmin=[], prcp=[];
  for (let d=0; d<days; d++) {
    const dt = new Date(year, 0, d+1);
    time.push(`${year}-${String(dt.getMonth()+1).padStart(2,'0')}-${String(dt.getDate()).padStart(2,'0')}`);
    tmax.push(hitFn(d,'hi'));
    tmin.push(hitFn(d,'lo'));
    prcp.push(hitFn(d,'pr'));
  }
  return {time, temperature_2m_max:tmax, temperature_2m_min:tmin, precipitation_sum:prcp};
}

test('low_lte counts freeze days', () => {
  const daily = makeDaily(2020, 365, (d,k) => k==='hi'?50 : (d<30?25:40));
  const r = processData(daily, 2020, 2020, 'low_lte', 32);
  assert(r[2020].count === 30, `expected 30, got ${r[2020].count}`);
});

test('high_gte counts heat days', () => {
  const daily = makeDaily(2020, 365, (d,k) => k==='hi'?(d<10?95:70) : 50);
  const r = processData(daily, 2020, 2020, 'high_gte', 90);
  assert(r[2020].count === 10, `expected 10, got ${r[2020].count}`);
});

test('precip_gte counts rainy days', () => {
  const daily = makeDaily(2020, 365, (d,k) => k==='pr'?(d<20?1.5:0) : 50);
  const r = processData(daily, 2020, 2020, 'precip_gte', 1.0);
  assert(r[2020].count === 20, `expected 20, got ${r[2020].count}`);
});

test('year with < 300 days returns null val/pct', () => {
  const time=['2020-01-01','2020-01-02'], tmax=[80,80], tmin=[50,50], prcp=[0,0];
  const r = processData({time,temperature_2m_max:tmax,temperature_2m_min:tmin,precipitation_sum:prcp}, 2020, 2020, 'high_gte', 70);
  assert(r[2020].val === null && r[2020].pct === null, `expected null val/pct`);
});

test('pct calculation correct', () => {
  // 365 days, 73 hit → 20%
  const daily = makeDaily(2020, 365, (d,k) => k==='hi'?(d<73?95:70) : 50);
  const r = processData(daily, 2020, 2020, 'high_gte', 90);
  assert(approx(r[2020].pct, 20, 0.01), `expected 20%, got ${r[2020].pct}`);
});

// ---- heatIndex + processHiCDD ----

function heatIndex(tF, rh) {
  if (tF < 80) return tF;
  const T = tF, R = rh;
  let hi = -42.379 + 2.04901523*T + 10.14333127*R
            - 0.22475541*T*R - 0.00683783*T*T - 0.05481717*R*R
            + 0.00122874*T*T*R + 0.00085282*T*R*R - 0.00000199*T*T*R*R;
  if (R < 13 && T <= 112) hi -= ((13 - R) / 4) * Math.sqrt((17 - Math.abs(T - 95)) / 17);
  if (R > 85 && T <= 87)  hi += ((R - 85) / 10) * ((87 - T) / 5);
  return hi;
}

function processHiCDD(daily, startYear, endYear) {
  const result = {};
  for (let y = startYear; y <= endYear; y++) result[y] = {sum: 0, days: 0};
  for (let i = 0; i < daily.time.length; i++) {
    const yr = parseInt(daily.time[i].slice(0, 4));
    if (!result[yr]) continue;
    const tMax = daily.temperature_2m_max[i];
    const rh   = daily.relative_humidity_2m_max?.[i] ?? daily.relative_humidity_2m_mean?.[i];
    if (tMax == null || rh == null) continue;
    const hi = heatIndex(tMax, rh);
    result[yr].sum  += Math.max(0, hi - 65);
    result[yr].days += 1;
  }
  const out = {};
  for (let y = startYear; y <= endYear; y++) {
    if (result[y].days >= 300) out[y] = {val: Math.round(result[y].sum)};
  }
  return out;
}

console.log('\nheatIndex');

test('below 80°F returns dry-bulb unchanged', () => {
  assert(heatIndex(75, 90) === 75, 'expected 75');
  assert(heatIndex(79, 100) === 79, 'expected 79');
});

test('80°F 40% RH — no adjustment needed', () => {
  const hi = heatIndex(80, 40);
  // Rothfusz at 80°F, 40% RH ≈ 80°F
  assert(approx(hi, 80, 2), `got ${hi.toFixed(1)}`);
});

test('95°F 60% RH → heat index above dry-bulb', () => {
  const hi = heatIndex(95, 60);
  assert(hi > 95, `expected > 95, got ${hi.toFixed(1)}`);
  assert(hi < 130, `expected < 130, got ${hi.toFixed(1)}`);
});

test('low RH adjustment reduces heat index', () => {
  const hiLow  = heatIndex(95, 10);
  const hiHigh = heatIndex(95, 50);
  assert(hiLow < hiHigh, `low RH should give lower HI: ${hiLow.toFixed(1)} vs ${hiHigh.toFixed(1)}`);
});

console.log('\nprocessHiCDD');

function makeOpenMeteo(year, days, tMaxFn, rhFn) {
  const time=[], tmax=[], tmin=[], prcp=[], rh=[];
  for (let d=0; d<days; d++) {
    const dt = new Date(year, 0, d+1);
    time.push(`${year}-${String(dt.getMonth()+1).padStart(2,'0')}-${String(dt.getDate()).padStart(2,'0')}`);
    tmax.push(tMaxFn(d));
    tmin.push(50);
    prcp.push(0);
    rh.push(rhFn(d));
  }
  return {time, temperature_2m_max:tmax, temperature_2m_min:tmin, precipitation_sum:prcp, relative_humidity_2m_max:rh};
}

test('all days below 80°F contribute (tMax-65) to HI-CDD', () => {
  // tMax=70 → HI=70 → CDD/day = 5; 365 days → 1825
  const daily = makeOpenMeteo(2020, 365, ()=>70, ()=>50);
  const r = processHiCDD(daily, 2020, 2020);
  assert(r[2020].val === 1825, `expected 1825, got ${r[2020].val}`);
});

test('days where HI <= 65 contribute 0', () => {
  // tMax=60 → HI=60 → CDD/day = max(0, 60-65) = 0
  const daily = makeOpenMeteo(2020, 365, ()=>60, ()=>50);
  const r = processHiCDD(daily, 2020, 2020);
  assert(r[2020].val === 0, `expected 0, got ${r[2020].val}`);
});

test('high humidity at 95°F inflates CDD vs dry-bulb', () => {
  const dailyWet = makeOpenMeteo(2020, 365, ()=>95, ()=>80);
  const dailyDry = makeOpenMeteo(2020, 365, ()=>95, ()=>20);
  const rWet = processHiCDD(dailyWet, 2020, 2020);
  const rDry = processHiCDD(dailyDry, 2020, 2020);
  assert(rWet[2020].val > rDry[2020].val, `wet should exceed dry: ${rWet[2020].val} vs ${rDry[2020].val}`);
});

test('year with < 300 days returns no entry', () => {
  const daily = makeOpenMeteo(2020, 100, ()=>90, ()=>60);
  const r = processHiCDD(daily, 2020, 2020);
  assert(r[2020] === undefined, `expected undefined`);
});

// ---- processHourly (ISD-Lite) ----

function processHourly(temps, startYear, endYear, metric, threshold) {
  const result = {};
  for (let y = startYear; y <= endYear; y++) {
    const t = temps[y];
    if (!t) continue;
    let fracSum = 0, days = 0, obs = 0;
    for (let d = 0; d < t.length / 24; d++) {
      let n = 0, hits = 0;
      for (let i = d * 24; i < d * 24 + 24; i++) {
        const v = t[i];
        if (v == null) continue;
        n++;
        if (metric === 'hours_lte' ? v <= threshold : v >= threshold) hits++;
      }
      obs += n;
      if (n >= 6) { fracSum += hits / n; days++; }
    }
    const ok = days >= 300;
    const frac = days ? fracSum / days : 0;
    const hours = Math.round(frac * t.length);
    result[y] = {total: obs, count: hours, val: ok ? hours : null, pct: ok ? frac * 100 : null};
  }
  return result;
}

console.log('\nprocessHourly');

// One °F value per hour of year; tempFn(dayIndex, hourOfDay) returns a value or null (missing)
function makeHourly(nDays, tempFn) {
  const t = [];
  for (let d = 0; d < nDays; d++) for (let h = 0; h < 24; h++) t.push(tempFn(d, h));
  return t;
}

test('full hourly year: 8 cold hours a day → one third of the year', () => {
  const t = makeHourly(366, (d, h) => h < 8 ? 20 : 50);
  const r = processHourly({2020: t}, 2020, 2020, 'hours_lte', 32);
  assert(r[2020].val === 2928, `expected 2928, got ${r[2020].val}`);
  assert(approx(r[2020].pct, 100/3), `expected 33.33%, got ${r[2020].pct}`);
});

test('hours_gte counts readings at or above threshold', () => {
  const t = makeHourly(366, (d, h) => h < 8 ? 20 : 50);
  const r = processHourly({2020: t}, 2020, 2020, 'hours_gte', 50);
  assert(r[2020].val === 5856, `expected 5856, got ${r[2020].val}`);
});

test('3-hourly Jan–Aug then hourly Sep–Dec gives the true total', () => {
  // Cold (20°F) every hour of the first 120 days, warm after; days before Sep 1 (day 243) keep only every 3rd hour
  const t = makeHourly(365, (d, h) => (d < 243 && h % 3 !== 0) ? null : (d < 120 ? 20 : 50));
  const r = processHourly({2021: t}, 2021, 2021, 'hours_lte', 32);
  assert(r[2021].val === 2880, `expected 2880 (120 cold days × 24h), got ${r[2021].val}`);
});

test('days with fewer than 6 readings are not counted; < 300 counted days → no value', () => {
  const t = makeHourly(366, (d, h) => h < 4 ? 20 : null);
  const r = processHourly({2020: t}, 2020, 2020, 'hours_lte', 32);
  assert(r[2020].val === null && r[2020].pct === null, `expected null, got ${r[2020].val}`);
});

test('year missing from the data has no entry', () => {
  const r = processHourly({}, 2020, 2020, 'hours_lte', 32);
  assert(r[2020] === undefined, 'expected undefined');
});

// ---- Summary ----

console.log(`\n${'─'.repeat(40)}`);
console.log(`  ${passed} passed  ${failed} failed  (${passed+failed} total)`);
if (failed > 0) process.exit(1);
