import { useId, useLayoutEffect, useMemo, useRef, useState, type CSSProperties, type FocusEvent, type PointerEvent } from 'react';
import { createPortal } from 'react-dom';
import type { ChangeTransition, LandChangeResult } from '../api/fieldwork';
import { LAND_COVER_CLASSES } from '../constants/landCover';
import './landTransitionMatrix.css';

const classes = LAND_COVER_CLASSES.filter((item) => item.class_id !== 1);
const standardNumber = new Intl.NumberFormat('zh-CN', { maximumFractionDigits: 2 });
const smallNumber = new Intl.NumberFormat('zh-CN', { maximumFractionDigits: 6 });
const shareNumber = new Intl.NumberFormat('zh-CN', { maximumFractionDigits: 1 });
const pair = (from: number, to: number) => `${from}-${to}`;

function areaLabel(areaM2: number) {
  const hectares = Math.abs(areaM2) / 10000;
  return (hectares < 0.01 ? smallNumber : standardNumber).format(hectares);
}

function changeLabel(area: number) {
  return `${area > 0 ? '+' : area < 0 ? '−' : ''}${areaLabel(area)} 公顷`;
}

function changeTone(area: number) {
  return area > 0 ? 'gain' : area < 0 ? 'loss' : 'neutral';
}

function aggregate(entries: ChangeTransition[]) {
  const areas = new Map<string, number>();
  const initial = Array<number>(8).fill(0);
  const final = Array<number>(8).fill(0);
  const incoming = Array<number>(8).fill(0);
  const outgoing = Array<number>(8).fill(0);

  for (const { from_class, to_class, area_m2 } of entries) {
    areas.set(pair(from_class, to_class), area_m2);
    initial[from_class] += area_m2;
    final[to_class] += area_m2;
    if (from_class !== to_class) {
      outgoing[from_class] += area_m2;
      incoming[to_class] += area_m2;
    }
  }

  return { areas, initial, final, incoming, outgoing };
}

type TooltipDetail = {
  title: string;
  rows: { label: string; value: string; tone?: ReturnType<typeof changeTone> }[];
};

type VisibleTooltip = { key: string; anchor: HTMLElement; detail: TooltipDetail };

function MatrixTooltip({ tooltip, id }: { tooltip: VisibleTooltip; id: string }) {
  const popup = useRef<HTMLDivElement>(null);

  useLayoutEffect(() => {
    const element = popup.current;
    if (!element) return;
    const anchor = tooltip.anchor.getBoundingClientRect();
    const width = element.offsetWidth;
    const height = element.offsetHeight;
    const boundary = document.documentElement;
    const gap = 8;
    const left = Math.max(gap, Math.min(anchor.left + (anchor.width - width) / 2, boundary.clientWidth - width - gap));
    const below = anchor.bottom + gap;
    const above = anchor.top - height - gap;
    const top = below + height <= boundary.clientHeight - gap ? below : Math.max(above, gap);
    element.style.left = `${left}px`;
    element.style.top = `${top}px`;
    element.style.visibility = 'visible';
  }, [tooltip]);

  return createPortal(
    <div ref={popup} id={id} role="tooltip" className="land-matrix-tooltip">
      <strong>{tooltip.detail.title}</strong>
      <dl>
        {tooltip.detail.rows.map(({ label, value, tone }) => <div key={label} className={tone ? `land-matrix-text-${tone}` : undefined}>
          <dt>{label}</dt><dd>{value}</dd>
        </div>)}
      </dl>
    </div>,
    document.body,
  );
}

type Props = {
  result: LandChangeResult;
  selected: string;
  onSelect: (key: string) => void;
};

export function LandTransitionMatrix({ result, selected, onSelect }: Props) {
  const id = useId();
  const tooltipId = id + '-area-detail';
  const [hovered, setHovered] = useState<VisibleTooltip | null>(null);
  const [focused, setFocused] = useState<VisibleTooltip | null>(null);
  const tooltip = hovered ?? focused;
  const fullMatrix = Array.isArray(result.class_matrix);
  const entries = result.class_matrix ?? result.transitions;
  const { areas, initial, final, incoming, outgoing } = useMemo(() => aggregate(entries), [entries]);
  const net = classes.map(({ class_id, label }) => ({
    id: class_id, label, area: Number((incoming[class_id] - outgoing[class_id]).toFixed(2)),
    hasMovement: incoming[class_id] > 0 || outgoing[class_id] > 0,
  }));
  const selectedStable = net.find((entry) => selected === pair(entry.id, entry.id) && entry.hasMovement);
  const closeTooltip = () => { setHovered(null); setFocused(null); };

  useLayoutEffect(() => {
    if (!tooltip) return;
    function dismiss() { setHovered(null); setFocused(null); }
    const escape = (event: KeyboardEvent) => { if (event.key === 'Escape') dismiss(); };
    window.addEventListener('keydown', escape);
    window.addEventListener('resize', dismiss);
    window.addEventListener('scroll', dismiss, true);
    return () => {
      window.removeEventListener('keydown', escape);
      window.removeEventListener('resize', dismiss);
      window.removeEventListener('scroll', dismiss, true);
    };
  }, [tooltip]);

  function toggle(key: string) {
    closeTooltip();
    onSelect(selected === key ? '' : key);
  }

  function tooltipEvents(key: string, detail: TooltipDetail) {
    return {
      'aria-describedby': tooltip?.key === key ? tooltipId : undefined,
      onPointerEnter: (event: PointerEvent<HTMLElement>) => {
        if (event.pointerType !== 'touch') setHovered({ key, anchor: event.currentTarget, detail });
      },
      onPointerLeave: () => setHovered((prior) => prior?.key === key ? null : prior),
      onFocus: (event: FocusEvent<HTMLElement>) => {
        if (event.currentTarget.matches(':focus-visible')) setFocused({ key, anchor: event.currentTarget, detail });
      },
      onBlur: () => setFocused((prior) => prior?.key === key ? null : prior),
    };
  }

  function classDetail(entry: typeof net[number], stableArea?: number): TooltipDetail {
    const classId = entry.id;
    return {
      title: stableArea === undefined ? `${entry.label} · 基期 → 对照期` : `${entry.label} → ${entry.label}`,
      rows: [
        ...(stableArea === undefined ? [] : [{ label: '保留面积', value: `${areaLabel(stableArea)} 公顷` }]),
        ...(fullMatrix ? [
          { label: '基期面积', value: `${areaLabel(initial[classId])} 公顷` },
          { label: '对照期面积', value: `${areaLabel(final[classId])} 公顷` },
        ] : []),
        { label: '转出', value: changeLabel(-outgoing[classId]), tone: 'loss' },
        { label: '转入', value: changeLabel(incoming[classId]), tone: 'gain' },
        { label: '净增减', value: changeLabel(entry.area), tone: changeTone(entry.area) },
      ],
    };
  }

  return <div className="land-matrix space-y-3">
    <div>
      <h2 id={id + '-title'} className="font-semibold">地类转移矩阵</h2>
      <p id={id + '-note'} className="mt-1 text-xs text-ink-2">基期（行）→ 对照期（列） · 单位为公顷</p>
    </div>
    {!fullMatrix && <p role="status" className="land-matrix-archive rounded px-2.5 py-2 text-xs">
      历史记录仅含转移面积，对角线的保留面积未保存。
    </p>}
    <div className="land-matrix-scroll" tabIndex={0} aria-labelledby={id + '-title'}>
      <table aria-describedby={id + '-note'}>
        <caption className="sr-only">基期至对照期地类面积矩阵</caption>
        <thead>
          <tr>
            <th scope="col" className="land-matrix-axis">基期 ↓</th>
            {classes.map((item) => <th key={item.class_id} scope="col">
              <span className="land-matrix-class" style={{ '--land-class': item.color } as CSSProperties}>{item.label}</span>
            </th>)}
          </tr>
        </thead>
        <tbody>
          {classes.map((from, index) => <tr key={from.class_id}>
            <th scope="row" className="land-matrix-axis">{from.label}</th>
            {classes.map((to) => {
              const key = pair(from.class_id, to.class_id);
              const area = areas.get(key) ?? 0;
              const stable = from.class_id === to.class_id;
              const missing = stable && !fullMatrix;
              const detail: TooltipDetail = missing ? {
                title: `${from.label} → ${to.label}`, rows: [{ label: '保留面积', value: '历史记录未保存' }],
              } : stable ? classDetail(net[index], area) : {
                title: `${from.label} → ${to.label}`,
                rows: [
                  { label: `基期 · ${from.label}转出`, value: changeLabel(-area), tone: 'loss' },
                  { label: `对照期 · ${to.label}转入`, value: changeLabel(area), tone: 'gain' },
                  { label: '转移面积', value: `${standardNumber.format(area)} ㎡` },
                  ...(fullMatrix && initial[from.class_id] > 0 ? [{
                    label: '占基期同类面积', value: `${shareNumber.format(100 * area / initial[from.class_id])}%`,
                  }] : []),
                ],
              };
              const events = tooltipEvents(key, detail);
              const value = areaLabel(area);
              return <td key={to.class_id}>
                {area > 0 ? <button type="button" className={`land-matrix-cell land-matrix-action ${stable ? 'land-matrix-stable' : 'land-matrix-flow land-matrix-gain'}`}
                  aria-label={`${detail.title}，${value} 公顷，定位地块`} aria-pressed={selected === key}
                  {...events} onClick={() => toggle(key)}>{value}</button>
                  : <span className={`land-matrix-cell ${missing ? 'land-matrix-missing' : 'land-matrix-zero'}`} {...events}>
                    {missing ? '—' : value}
                  </span>}
              </td>;
            })}
          </tr>)}
        </tbody>
        <tfoot>
          <tr>
            <th scope="row" className="land-matrix-axis">净增减</th>
            {net.map((entry) => {
              const key = `net:${entry.id}`;
              const value = areaLabel(entry.area);
              const classes = `land-matrix-cell land-matrix-${changeTone(entry.area)}`;
              const events = tooltipEvents(key, classDetail(entry));
              return <td key={entry.id}>
                {entry.hasMovement ? <button type="button" className={`${classes} land-matrix-action`}
                  aria-label={`${entry.label}净增减 ${changeLabel(entry.area)}，定位地块`} aria-pressed={selected === key}
                  {...events} onClick={() => toggle(key)}>{value}</button>
                  : <span className={classes} {...events}>{value}</span>}
              </td>;
            })}
          </tr>
        </tfoot>
      </table>
    </div>
    <div className="flex flex-wrap items-center gap-x-3 gap-y-2 text-xs text-ink-2">
      <span className="land-matrix-legend land-matrix-legend-gain">转入或净增加</span>
      <span className="land-matrix-legend land-matrix-legend-loss">净减少</span>
      <span className="land-matrix-legend land-matrix-legend-stable">地类保留</span>
      {selectedStable && <button type="button" className="text-accent-ink underline underline-offset-2" onClick={() => toggle(`net:${selectedStable.id}`)}>
        定位{selectedStable.label}转入与转出地块
      </button>}
    </div>
    {tooltip && <MatrixTooltip tooltip={tooltip} id={tooltipId} />}
  </div>;
}
