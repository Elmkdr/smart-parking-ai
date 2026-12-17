/**
 * Chart colours. Validated with the dataviz palette validator (light surface #fff):
 *   space states  free #008a17 · reserved #257de0 · occupied #ec4647
 *   -> all checks pass (adjacent CVD ΔE >= 7.4 tritan / 23 protan, normal-vision ΔE >= 29).
 *   Because one CVD pair sits in the 6-8 band, every use carries a second cue
 *   (legend + text counts + tooltip), never colour alone.
 * Single-series charts use one hue (series-1) and no legend box.
 */
export const CHART = {
  series1: '#257de0',
  series1Soft: '#cce3fd',
  free: '#008a17',
  reserved: '#257de0',
  occupied: '#ec4647',
  offline: '#94a3b8',
  grid: '#e3e9f5', // navy-100: recessive
  axis: '#5f7fc0', // navy-400
  text: '#0b1f4b',
  surface: '#ffffff',
}

export const axisProps = {
  stroke: CHART.grid,
  tick: { fill: CHART.axis, fontSize: 12 },
  tickLine: false,
  axisLine: { stroke: CHART.grid },
}
