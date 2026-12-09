import { useEffect, useMemo, useRef, useState } from 'react';
import { ChevronRight, Crosshair, Folder } from 'lucide-react';
import { LAND_COVER_CLASSES, type LandCoverClassMeta } from '../constants/landCover';
import type { ClassId, PolygonFeature } from '../types/api';

interface ParcelChecks {
  checkedIds: ReadonlySet<string>;
  onToggle: (id: string) => void;
}

interface ParcelReveal {
  feature: PolygonFeature;
  onVisible: (id: string) => void;
}

interface LowConfidenceDirectoryProps {
  features: readonly PolygonFeature[];
  selectedId: string | null;
  onFocusFeature: (feature: PolygonFeature) => void;
  checks?: ParcelChecks;
  reveal?: ParcelReveal;
}

function LowConfidenceCategory({ category, features, selectedId, onFocusFeature, checks, reveal }:
  LowConfidenceDirectoryProps & { category: LandCoverClassMeta }
) {
  const [expanded, setExpanded] = useState(false);
  const targetRow = useRef<HTMLLIElement>(null);

  useEffect(() => {
    if (reveal) setExpanded(true);
  }, [reveal]);

  useEffect(() => {
    if (!expanded || !reveal || !targetRow.current) return;
    targetRow.current.scrollIntoView({ block: 'nearest' });
    reveal.onVisible(reveal.feature.id);
  }, [expanded, reveal]);

  return (
    <details
      open={expanded}
      className="group/category rounded border border-line bg-surface"
      onToggle={(event) => setExpanded(event.currentTarget.open)}
    >
      <summary className="flex cursor-pointer list-none items-center gap-1.5 rounded px-2 py-1.5 text-ink hover:bg-raised [&::-webkit-details-marker]:hidden">
        <ChevronRight aria-hidden="true" className="h-3 w-3 shrink-0 text-ink-3 group-open/category:rotate-90" />
        <span
          aria-hidden="true"
          className="h-2.5 w-2.5 shrink-0 rounded-[2px] border"
          style={{ backgroundColor: category.color, borderColor: category.borderColor }}
        />
        <span className="flex-1">{category.label}</span>
        <span className="font-mono-tabular text-[11px] text-ink-3">{features.length} 处</span>
      </summary>
      {expanded && (
        features.length > 0 ? (
          <ul className="space-y-1 border-t border-line p-1.5">
            {features.map((feature) => {
              const confidence = ((feature.properties.confidence ?? 0) * 100).toFixed(0);
              const done = checks?.checkedIds.has(feature.id);
              return (
                <li
                  key={feature.id}
                  ref={reveal?.feature.id === feature.id ? targetRow : undefined}
                  data-review-parcel={feature.id}
                  className={`flex items-center rounded border transition-colors ${
                    selectedId === feature.id
                      ? 'border-danger/30 bg-danger-soft text-danger'
                      : 'border-line bg-subtle text-ink-2 hover:border-danger/30'
                  }`}
                >
                  {checks && (
                    <input
                      type="checkbox"
                      checked={done}
                      onChange={() => checks.onToggle(feature.id)}
                      className="ml-2 shrink-0 cursor-pointer accent-accent"
                      aria-label={`标记已核查 ${feature.id}`}
                      title="标记已核查"
                    />
                  )}
                  <button
                    type="button"
                    onClick={() => onFocusFeature(feature)}
                    aria-pressed={selectedId === feature.id}
                    aria-label={`定位${category.label}地块 ${feature.id}，置信度 ${confidence}%`}
                    title={`定位地块 ${feature.id}`}
                    className="flex min-w-0 flex-1 cursor-pointer items-center gap-1.5 rounded px-2 py-1.5 text-left text-[11.5px]"
                  >
                    <Crosshair aria-hidden="true" className="h-3 w-3 shrink-0 text-danger" />
                    <span className={`min-w-0 flex-1 truncate font-mono-tabular text-[10.5px] text-ink-3 ${done ? 'line-through' : ''}`}>
                      {feature.id}
                    </span>
                    <span className="shrink-0 font-mono-tabular font-medium text-danger">{confidence}%</span>
                  </button>
                </li>
              );
            })}
          </ul>
        ) : (
          <p className="border-t border-line px-3 py-2 text-[11px] text-ink-3">本类暂无待复核地块</p>
        )
      )}
    </details>
  );
}

export function LowConfidenceDirectory({ features, selectedId, onFocusFeature, checks, reveal }: LowConfidenceDirectoryProps) {
  const [expanded, setExpanded] = useState(false);
  const featuresByClass = useMemo(() => {
    const grouped = new Map<ClassId, PolygonFeature[]>(
      LAND_COVER_CLASSES.map(({ class_id }) => [class_id, []]),
    );
    for (const feature of features) {
      grouped.get(feature.properties.class_id)?.push(feature);
    }
    return grouped;
  }, [features]);

  useEffect(() => {
    if (reveal) setExpanded(true);
  }, [reveal]);

  return (
    <details
      open={expanded}
      className="group/directory rounded border border-line bg-subtle"
      onToggle={(event) => setExpanded(event.currentTarget.open)}
    >
      <summary className="flex cursor-pointer list-none items-center gap-1.5 rounded px-2 py-2 text-[11px] font-medium text-danger hover:bg-raised [&::-webkit-details-marker]:hidden">
        <ChevronRight aria-hidden="true" className="h-3 w-3 shrink-0 group-open/directory:rotate-90" />
        <Folder aria-hidden="true" className="h-3.5 w-3.5 shrink-0" />
        <span className="flex-1">待复核低置信度地块</span>
        <span className="shrink-0 font-mono-tabular">{features.length} 处</span>
      </summary>
      {expanded && (
        <div className="space-y-1 border-t border-line p-1.5">
          {LAND_COVER_CLASSES.map((category) => (
            <LowConfidenceCategory
              key={category.class_id}
              category={category}
              features={featuresByClass.get(category.class_id) ?? []}
              selectedId={selectedId}
              onFocusFeature={onFocusFeature}
              checks={checks}
              reveal={reveal?.feature.properties.class_id === category.class_id ? reveal : undefined}
            />
          ))}
        </div>
      )}
    </details>
  );
}
