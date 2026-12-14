// Investigation cards. Live ones call /api/investigate/<id>; locked ones say what data they need.
const f2 = x => (x === null || x === undefined || Number.isNaN(x)) ? '–' : (+x).toFixed(2);
const pct = x => (x === null || x === undefined) ? '–' : (100 * x).toFixed(1) + '%';

export const INVESTIGATIONS = [
  {
    id: 'edge', run: true, tags: ['any labelled data', 'run first'],
    q: 'Is the classifier tracking edges and density instead of tissue?',
    w: 'Interior-only performance, a geometry-only null model, and edge-matched group spectra.',
    why: 'Edges, holes and thin or dense tissue are where scatter lives. In fibrotic lung, “fibrotic” also means less air. If the classifier mostly sees geometry or scatter, its class map is a density map.',
    steps: [
      ['Map the dispersive scatter term. Edges should light up and the bulk should stay flat.',
        r => r.controls.ok ? `edge median ${f2(r.controls.edge_median)} vs interior ${f2(r.controls.interior_median)} (×${f2(r.controls.ratio)})` : r.controls.note],
      ['Train the quick classifier on other slides (current preprocessing) and score it on this one: all pixels vs interior vs near edges.',
        r => `macro-F1 all ${f2(r.numbers.macro_f1_all)} · interior ${f2(r.numbers.macro_f1_interior)} · near edge ${f2(r.numbers.macro_f1_near_edge)}`],
      ['Null model that sees only geometry (distance to edge, local tissue density).',
        r => `geometry-only macro-F1 ${f2(r.numbers.null_geometry_f1)}`],
      ['Compare the two main classes on interior pixels, matched for distance to edge.',
        r => r.groups ? `A = ${r.groups[0]}, B = ${r.groups[1]}` : 'needs two labelled classes'],
    ],
  },
  {
    id: 'errors', run: true, tags: ['any labelled data'],
    q: 'Where and why is the model wrong?',
    w: 'Every error gets a cause: unseen class, tissue edge, unfamiliar spectrum, label boundary, low margin, or confidently wrong.',
    why: 'An F1 number hides whether errors are fixable (bad labels at boundaries, missing classes) or real (confident mistakes on familiar spectra). The map shows where each kind sits.',
    steps: [
      ['Train on other slides, predict this one.', r => r.numbers.split],
      ['Assign each error a cause, in that order of priority.', r => Object.entries(r.numbers.counts).filter(([k, v]) => k !== 'correct' && v).map(([k, v]) => `${k} ${v}`).join(' · ') || 'no errors'],
      ['Error rate by true class (classes never seen in training are marked).', r => Object.entries(r.numbers.per_class).map(([k, v]) => `${k} ${pct(v.error_rate)}${v.seen_in_training ? '' : ' (unseen)'}`).join(' · ')],
      ['Compare the worst seen class’s errors (A) with correct pixels (B).', r => r.groups ? `A = ${r.groups[0]}, B = ${r.groups[1]}` : '–'],
    ],
  },
  {
    id: 'scatter', run: true, tags: ['descatter'],
    q: 'Do predictions survive scatter correction?',
    w: 'Train with and without EMSC + KK + Mie terms; map the pixels that flip; check Amide I shift against scatter.',
    why: 'If a conclusion changes when scatter is corrected, it was partly about scatter. RMieS can move Amide I by as much as the α-helix/β-sheet gap.',
    steps: [
      ['Train and predict with scatter correction off (no EMSC), then on (EMSC + KK + Mie). Other settings as current.', r => `macro-F1 ${f2(r.numbers.macro_f1_uncorrected)} → ${f2(r.numbers.macro_f1_corrected)}`],
      ['Map pixels whose class flips.', r => `${pct(r.numbers.flip_fraction_all)} flip · near edge ${pct(r.numbers.flip_fraction_near_edge)} · interior ${pct(r.numbers.flip_fraction_interior)}`],
      ['Does the Amide I shift track the scatter term?', r => `Spearman ρ = ${f2(r.numbers.spearman_amide1_shift_vs_dispersive)}`],
      ['Compare flipped pixels (A) with stable interior pixels (B), edge-matched.', r => `A = flipped, B = stable`],
    ],
  },
  {
    id: 'domain', run: true, tags: ['cross-sensor', 'needs ≥2 slides'],
    q: 'Which bands carry the slide or instrument shift?',
    w: 'How separable the groups are from spectra alone, and where group differences beat class differences.',
    why: 'The cross-sensor collapse came partly from disjoint per-sensor manifolds. Bands where group identity dominates class identity are the ones a model can cheat with.',
    steps: [
      ['Pool pixels from every cube, preprocessed identically.', r => `groups: ${r.numbers.groups.join(', ')}`],
      ['Can a linear model tell the groups apart?', r => `balanced accuracy ${f2(r.numbers.balanced_accuracy)} (chance ${f2(r.numbers.chance)})`],
      ['Per-band Fisher ratio: groups vs classes (chart on the right).', r => r.numbers.top_bands.slice(0, 4).map(t => `${t.wn.toFixed(0)}`).join(', ') + ' cm⁻¹'],
    ],
  },
  { id: 'histo', locked: 'needs rat lung + registered trichrome/H&E', tags: ['rat lung'],
    q: 'Does the fibrosis map agree with histology?', w: 'Within-animal agreement with a registered serial section, against a shifted-overlay null.' },
  { id: 'transfer', locked: 'needs rat lung QCL + FT-IR', tags: ['QCL ⇄ FT-IR'],
    q: 'Why does an FT-IR model drop on QCL?', w: 'Split the gap: band subset → resolution → instrument optics.' },
  { id: 'agree', locked: 'needs both instruments on one section', tags: ['QCL ⇄ FT-IR'],
    q: 'Do QCL and FT-IR agree pixel by pixel?', w: 'Per-band agreement and a residual map, against a repeat-scan noise floor.' },
  { id: 'collagen', locked: 'needs rat lung annotations', tags: ['rat lung'],
    q: 'Normal collagen or fibrosis?', w: 'Vessels and pleura vs parenchyma; do published band ratios hold in rat?' },
];
