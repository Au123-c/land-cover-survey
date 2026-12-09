import { useEffect, useMemo, useRef, useState } from 'react';
import { createSearchParams, useNavigate, useParams, useSearchParams } from 'react-router-dom';
import { BuildingStatsPanel } from '../components/BuildingStatsPanel';
import { SurveyToolsNav } from '../components/SurveyToolsNav';
import { useQueries, useQuery } from '@tanstack/react-query';
import * as echarts from 'echarts';
import {
  AlertCircle,
  BarChart3,
  Download,
  FileCode2,
  FileSpreadsheet,
  FileStack,
  Globe,
  ImageDown,
  Layers,
  Map as MapIcon,
  PieChart,
  Server,
} from 'lucide-react';
import { exportApi, imagesApi, statsApi, tasksApi, USE_MOCK } from '../api/endpoints';
import {
  ALL_CLASS_IDS,
  LAND_COVER_MAP,
  TASK_STATUS_META,
  canViewTaskPolygons,
} from '../constants/landCover';
import { useI18n } from '../i18n/translations';
import { useAuthStore } from '../stores/authStore';
import { useToastStore } from '../stores/toastStore';
import { useUiStore } from '../stores/uiStore';
import { ApiError, type ExportCrs, type ExportFormat, type Stats, type Task } from '../types/api';
import { chartTheme, watchTheme } from '../utils/chartTheme';

type ViewMode = 'single' | 'compare';
type AreaUnit = 'mu' | 'm2';
type CompareMetric = 'share' | 'area';

const COMPARE_GRID_LEFT = 100;
const COMPARE_GRID_RIGHT = 20;
const COMPARE_CATEGORY_WIDTH = 124;

function formatAreaMu(val: number): string {
  return val.toLocaleString('zh-CN', { minimumFractionDigits: 2, maximumFractionDigits: 2 });
}

function formatAreaM2(val: number): string {
  return val.toLocaleString('zh-CN', { minimumFractionDigits: 1, maximumFractionDigits: 1 });
}

function formatPercent(ratio: number): string {
  return `${(ratio * 100).toFixed(1)}%`;
}

function triggerDownload(blob: Blob, filename: string) {
  const url = URL.createObjectURL(blob);
  const a = document.createElement('a');
  a.href = url;
  a.download = filename;
  document.body.appendChild(a);
  a.click();
  document.body.removeChild(a);
  setTimeout(() => URL.revokeObjectURL(url), 1000);
}

function downloadDataUrl(dataUrl: string, filename: string) {
  const a = document.createElement('a');
  a.href = dataUrl;
  a.download = filename;
  document.body.appendChild(a);
  a.click();
  document.body.removeChild(a);
}

function escapeCsvCell(value: string | number): string {
  const text = String(value);
  if (/[",\n\r]/.test(text)) {
    return `"${text.replace(/"/g, '""')}"`;
  }
  return text;
}

function filenamePart(value: string, limit: number): string {
  return value.replace(/[\\/:*?"<>|\u0000-\u001f]/g, '_').slice(0, limit);
}

export function AreaStatsPage() {
  const { id: routeTaskId } = useParams<{ id?: string }>();
  const navigate = useNavigate();
  const [searchParams] = useSearchParams();
  const requestedImageId = !USE_MOCK ? searchParams.get('imageId') ?? '' : '';
  const user = useAuthStore((s) => s.user);
  const theme = useUiStore((s) => s.theme);
  const { lang, t, classLabel, statusLabel } = useI18n();
  const pushToast = useToastStore((s) => s.push);

  const [viewMode, setViewMode] = useState<ViewMode>('single');
  const [unit, setUnit] = useState<AreaUnit>('mu');
  const [compareMetric, setCompareMetric] = useState<CompareMetric>('share');
  const [exportCrs, setExportCrs] = useState<ExportCrs>('EPSG:4326');
  const [exportingFormat, setExportingFormat] = useState<ExportFormat | null>(null);

  const barChartElRef = useRef<HTMLDivElement | null>(null);
  const pieChartElRef = useRef<HTMLDivElement | null>(null);
  const compareChartElRef = useRef<HTMLDivElement | null>(null);
  const barChartRef = useRef<echarts.ECharts | null>(null);
  const pieChartRef = useRef<echarts.ECharts | null>(null);
  const compareChartRef = useRef<echarts.ECharts | null>(null);

  const tasksQuery = useQuery({
    queryKey: ['tasks', 'stats-selectable', user?.id],
    queryFn: () => tasksApi.list({ page: 1, page_size: 100, sort: 'created_at_desc' }),
    enabled: Boolean(user),
  });

  const analyzableTasks = useMemo<Task[]>(() => {
    const all = tasksQuery.data?.items ?? [];
    if (user?.role === 'admin') {
      return all.filter((item) => item.status === 'done');
    }
    return all.filter((item) => canViewTaskPolygons(item));
  }, [tasksQuery.data, user?.role]);

  const [selectedTaskId, setSelectedTaskId] = useState<string>('');

  useEffect(() => {
    if (analyzableTasks.length === 0) {
      setSelectedTaskId('');
      return;
    }
    if (routeTaskId && analyzableTasks.some((item) => item.id === routeTaskId)) {
      setSelectedTaskId(routeTaskId);
      return;
    }
    if (!selectedTaskId || !analyzableTasks.some((item) => item.id === selectedTaskId)) {
      setSelectedTaskId(analyzableTasks[0].id);
    }
  }, [analyzableTasks, routeTaskId, selectedTaskId]);

  const activeTask = useMemo(
    () => analyzableTasks.find((item) => item.id === selectedTaskId) ?? null,
    [analyzableTasks, selectedTaskId],
  );

  const requestedTask = useQuery({
    queryKey: ['task', routeTaskId],
    queryFn: () => tasksApi.get(routeTaskId!),
    enabled: !USE_MOCK && Boolean(routeTaskId && user),
  });
  const buildingTask = routeTaskId ? requestedTask.data ?? (activeTask?.id === routeTaskId ? activeTask : null) : activeTask;
  const useLandCoverTask = Boolean(activeTask && (USE_MOCK || !routeTaskId || routeTaskId === activeTask.id));
  const imagesQuery = useQuery({
    queryKey: ['images', activeTask?.id],
    queryFn: () => imagesApi.list(activeTask!.id),
    enabled: !USE_MOCK && useLandCoverTask && viewMode === 'single',
  });
  const activeImage = requestedImageId && !imagesQuery.isError
    ? imagesQuery.data?.items.find((image) => image.id === requestedImageId) : undefined;
  const missingImage = Boolean(requestedImageId && imagesQuery.isSuccess && !activeImage);

  const statsQuery = useQuery({
    queryKey: ['stats', activeTask?.id, activeTask?.current_version, 'full-page', requestedImageId],
    queryFn: async () => {
      const statistics = await statsApi.get(activeTask!.id, activeImage ? { version: activeTask!.current_version, image_id: activeImage.id } : undefined);
      if (activeImage && statistics.scope !== 'image') {
        throw new Error(lang === 'en' ? 'The server did not return image-specific statistics.' : '服务端尚未返回这张影像的独立统计。');
      }
      return statistics;
    },
    enabled: useLandCoverTask && (!requestedImageId || Boolean(activeImage)),
  });

  const compareQueries = useQueries({
    queries: analyzableTasks.map((task) => ({
      queryKey: ['stats', task.id, task.current_version, 'compare'],
      queryFn: () => statsApi.get(task.id),
      enabled: viewMode === 'compare' && analyzableTasks.length > 0,
    })),
  });

  const compareRows = useMemo(() => {
    return analyzableTasks
      .map((task, idx) => ({
        task,
        stats: compareQueries[idx]?.data as Stats | undefined,
      }))
      .filter((row): row is { task: Task; stats: Stats } => Boolean(row.stats));
  }, [analyzableTasks, compareQueries]);

  const activeStats = !statsQuery.isError && (!requestedImageId || activeImage) ? statsQuery.data ?? null : null;
  const scopedExportBlocked = Boolean(requestedImageId && (!activeImage || !activeStats));
  const exportName = `${filenamePart(activeTask?.name ?? 'task', 65)}${activeImage ? `_${filenamePart(activeImage.filename, 75)}` : ''}`;

  const summaryMetrics = useMemo(() => {
    if (!activeStats) {
      return { totalPolygons: 0, dominantItem: null as Stats['items'][number] | null };
    }
    const totalPolygons = activeStats.items.reduce((acc, item) => acc + item.polygon_count, 0);
    const dominantItem = activeStats.total_area_m2 > 0
      ? [...activeStats.items].sort((a, b) => b.area_m2 - a.area_m2)[0] ?? null
      : null;
    return { totalPolygons, dominantItem };
  }, [activeStats]);

  // Single-area Bar & Donut charts
  useEffect(() => {
    if (viewMode !== 'single') return;
    if (!activeStats) {
      barChartRef.current?.clear();
      pieChartRef.current?.clear();
      return;
    }

    const unitLabel = unit === 'mu' ? t('unit_mu') : t('unit_m2');

    const render = () => {
      const ct = chartTheme();
      const textColor = ct.ink;
      const mutedColor = ct.inkMuted;
      const splitLineColor = ct.grid;
      const axisLineColor = ct.border;
      const tooltipBg = ct.tooltipBg;
      const tooltipBorder = ct.border;
      const pieBorderColor = ct.surface;

      if (barChartElRef.current) {
        if (!barChartRef.current) {
          barChartRef.current = echarts.init(barChartElRef.current);
        }
        const chart = barChartRef.current;
        const items = activeStats.items;
        chart.setOption({
          animationDuration: 300,
          tooltip: {
            trigger: 'axis',
            axisPointer: { type: 'shadow' },
            backgroundColor: tooltipBg,
            borderColor: tooltipBorder,
            textStyle: { color: textColor, fontSize: 12 },
            formatter: (params: unknown) => {
              const list = Array.isArray(params) ? params : [params];
              const idx = (list[0] as { dataIndex?: number })?.dataIndex ?? 0;
              const row = items[idx];
              if (!row) return '';
              const meta = LAND_COVER_MAP[row.class_id];
              return [
                `<div style="font-weight:600;margin-bottom:4px;"><span style="display:inline-block;width:8px;height:8px;border-radius:2px;background:${meta.color};margin-right:6px;"></span>${classLabel(row.class_id)}</div>`,
                `<div>${t('col_area_mu')}: <b>${formatAreaMu(row.area_mu)}</b></div>`,
                `<div>${t('col_area_m2')}: <b>${formatAreaM2(row.area_m2)}</b></div>`,
                `<div>${t('col_count')}: <b>${row.polygon_count}</b> · ${formatPercent(row.ratio)}</div>`,
              ].join('');
            },
          },
          grid: { left: 56, right: 24, top: 20, bottom: 32 },
          xAxis: {
            type: 'category',
            data: items.map((i) => classLabel(i.class_id)),
            axisLine: { lineStyle: { color: axisLineColor } },
            axisTick: { show: false },
            axisLabel: { color: textColor, fontSize: 11.5 },
          },
          yAxis: {
            type: 'value',
            name: unitLabel,
            nameTextStyle: { color: mutedColor, fontSize: 11, padding: [0, 0, 0, -10] },
            axisLabel: { color: mutedColor, fontSize: 11 },
            splitLine: { lineStyle: { color: splitLineColor } },
          },
          series: [
            {
              type: 'bar',
              barMaxWidth: 34,
              data: items.map((i) => ({
                value: unit === 'mu' ? i.area_mu : i.area_m2,
                itemStyle: {
                  color: LAND_COVER_MAP[i.class_id].color,
                  borderRadius: [3, 3, 0, 0],
                },
              })),
              label: {
                show: true,
                position: 'top',
                color: mutedColor,
                fontSize: 10.5,
                formatter: (p: { dataIndex: number }) => {
                  const ratio = items[p.dataIndex]?.ratio ?? 0;
                  return ratio >= 0.01 ? `${(ratio * 100).toFixed(1)}%` : '';
                },
              },
            },
          ],
        });
      }

      if (pieChartElRef.current) {
        if (!pieChartRef.current) {
          pieChartRef.current = echarts.init(pieChartElRef.current);
        }
        const chart = pieChartRef.current;
        const nonZero = activeStats.items.filter((i) => i.area_m2 > 0);
        chart.setOption({
          animationDuration: 300,
          tooltip: {
            trigger: 'item',
            backgroundColor: tooltipBg,
            borderColor: tooltipBorder,
            textStyle: { color: textColor, fontSize: 12 },
            formatter: (p: { data?: { classId: number; areaMu: number; areaM2: number; ratio: number } }) => {
              const d = p.data;
              if (!d) return '';
              const cid = d.classId as Stats['items'][number]['class_id'];
              return `<div style="font-weight:600;margin-bottom:4px;">${classLabel(cid)}</div><div>${formatAreaMu(d.areaMu)} ${t('unit_mu')} (${formatPercent(d.ratio)})</div>`;
            },
          },
          legend: {
            bottom: 4,
            itemWidth: 10,
            itemHeight: 10,
            textStyle: { color: mutedColor, fontSize: 11 },
          },
          series: [
            {
              type: 'pie',
              radius: ['46%', '70%'],
              center: ['50%', '43%'],
              avoidLabelOverlap: true,
              itemStyle: {
                borderColor: pieBorderColor,
                borderWidth: 2,
              },
              label: {
                show: true,
                color: textColor,
                fontSize: 11,
                formatter: '{b} {d}%',
              },
              data: nonZero.map((i) => ({
                name: classLabel(i.class_id),
                value: i.area_m2,
                classId: i.class_id,
                areaMu: i.area_mu,
                areaM2: i.area_m2,
                ratio: i.ratio,
                itemStyle: { color: LAND_COVER_MAP[i.class_id].color },
              })),
            },
          ],
        });
      }
    };

    render();
    const unsubscribe = watchTheme(render);

    const handleResize = () => {
      barChartRef.current?.resize();
      pieChartRef.current?.resize();
    };
    window.addEventListener('resize', handleResize);
    return () => {
      unsubscribe();
      window.removeEventListener('resize', handleResize);
    };
  }, [activeStats, classLabel, lang, t, theme, unit, viewMode]);

  // Cross-area comparison stacked bar chart
  useEffect(() => {
    const chartEl = compareChartElRef.current;
    if (viewMode !== 'compare' || compareRows.length === 0 || !chartEl) return;

    const showShare = compareMetric === 'share';
    const unitLabel = t(unit === 'mu' ? 'unit_mu' : 'unit_m2');
    const areaKey = unit === 'mu' ? 'area_mu' : 'area_m2';
    const totalAreaKey = unit === 'mu' ? 'total_area_mu' : 'total_area_m2';
    const formatArea = unit === 'mu' ? formatAreaMu : formatAreaM2;
    const taskNames = new Map(compareRows.map(({ task }) => [task.id, task.name]));
    const chartRows = compareRows.map(({ task, stats }) => ({
      task,
      stats,
      itemsByClass: new Map(stats.items.map((item) => [item.class_id, item])),
      classifiedAreaM2: stats.items.reduce((total, item) => total + item.area_m2, 0),
    }));

    const render = () => {
      if (!compareChartRef.current) {
        compareChartRef.current = echarts.init(chartEl);
      }
      const chart = compareChartRef.current;
      const ct = chartTheme();
      const textColor = ct.ink;
      const mutedColor = ct.inkMuted;
      const splitLineColor = ct.grid;
      const axisLineColor = ct.border;
      const tooltipBg = ct.tooltipBg;
      const tooltipBorder = ct.border;

      chart.setOption({
        animationDuration: 300,
        tooltip: {
          trigger: 'axis',
          axisPointer: { type: 'shadow' },
          appendToBody: true,
          backgroundColor: tooltipBg,
          borderColor: tooltipBorder,
          textStyle: { color: textColor, fontSize: 12 },
          formatter: (params: unknown) => {
            const entries = (Array.isArray(params) ? params : [params]) as {
              dataIndex: number;
              seriesIndex: number;
              marker?: string;
            }[];
            const row = chartRows[entries[0]?.dataIndex];
            if (!row) return '';

            return [
              `<div style="font-weight:600">${echarts.format.encodeHTML(row.task.name)}</div>`,
              `<div style="margin-bottom:4px">${lang === 'en' ? 'Total area' : '总面积'} ${formatArea(row.stats[totalAreaKey])} ${unitLabel}</div>`,
              ...entries.map(({ seriesIndex, marker }) => {
                const cid = ALL_CLASS_IDS[seriesIndex];
                const item = row.itemsByClass.get(cid);
                const ratio = row.classifiedAreaM2 > 0 ? (item?.area_m2 ?? 0) / row.classifiedAreaM2 : 0;
                return `<div>${marker ?? ''}${classLabel(cid)} ${formatArea(item?.[areaKey] ?? 0)} ${unitLabel} (${formatPercent(ratio)})</div>`;
              }),
            ].join('');
          },
        },
        legend: {
          type: 'scroll',
          top: 0,
          itemWidth: 10,
          itemHeight: 10,
          textStyle: { color: mutedColor, fontSize: 11 },
        },
        grid: { left: COMPARE_GRID_LEFT, right: COMPARE_GRID_RIGHT, top: 44, bottom: 54 },
        xAxis: {
          type: 'category',
          boundaryGap: true,
          data: chartRows.map(({ task }) => task.id),
          axisLine: { lineStyle: { color: axisLineColor } },
          axisTick: { alignWithLabel: true, interval: 0 },
          axisLabel: {
            align: 'center',
            interval: 0,
            width: COMPARE_CATEGORY_WIDTH - 12,
            height: 30,
            lineHeight: 15,
            overflow: 'break',
            lineOverflow: 'truncate',
            color: textColor,
            fontSize: 11,
            formatter: (id: string) => taskNames.get(id) ?? id,
          },
        },
        yAxis: {
          type: 'value',
          min: 0,
          max: showShare ? 100 : null,
          interval: showShare ? 25 : null,
          name: showShare ? (lang === 'en' ? 'Land cover share' : '地表覆盖占比') : unitLabel,
          nameTextStyle: { color: mutedColor, fontSize: 11 },
          axisLabel: {
            color: mutedColor,
            fontSize: 11,
            formatter: (value: number) => showShare ? `${value}%` : value.toLocaleString('en-US'),
          },
          splitLine: { lineStyle: { color: splitLineColor } },
        },
        series: ALL_CLASS_IDS.map((cid) => ({
          name: classLabel(cid),
          type: 'bar',
          stack: 'total',
          barMaxWidth: 44,
          itemStyle: { color: LAND_COVER_MAP[cid].color },
          data: chartRows.map(({ itemsByClass, classifiedAreaM2 }) => {
            const item = itemsByClass.get(cid);
            if (!showShare) return item?.[areaKey] ?? 0;
            return classifiedAreaM2 > 0 ? ((item?.area_m2 ?? 0) / classifiedAreaM2) * 100 : 0;
          }),
        })),
      });
    };

    render();
    const unsubscribe = watchTheme(render);

    const resizeObserver = new ResizeObserver(() => compareChartRef.current?.resize());
    resizeObserver.observe(chartEl);
    return () => {
      unsubscribe();
      resizeObserver.disconnect();
    };
  }, [classLabel, compareMetric, compareRows, lang, t, theme, unit, viewMode]);

  useEffect(() => {
    return () => {
      barChartRef.current?.dispose();
      pieChartRef.current?.dispose();
      compareChartRef.current?.dispose();
      barChartRef.current = null;
      pieChartRef.current = null;
      compareChartRef.current = null;
    };
  }, [viewMode]);

  const handleSelectTask = (nextId: string) => {
    setSelectedTaskId(nextId);
    if (routeTaskId || requestedImageId) {
      navigate(`/tasks/${nextId}/stats`, { replace: true });
    }
  };

  const handleSelectImage = (imageId: string) => {
    if (!activeTask) return;
    navigate({ pathname: `/tasks/${activeTask.id}/stats`, search: imageId ? createSearchParams({ imageId }).toString() : '' }, { replace: true });
  };

  const handleOpenInMap = (task: Task, imageId?: string) => {
    const search = imageId ? `?${createSearchParams({ imageId })}` : '';
    if (user?.role === 'admin') {
      navigate(`/archive/${task.id}${search}`);
    } else if (user?.role === 'reviewer') {
      navigate(`/reviews/${task.id}${search}`);
    } else {
      navigate(`/tasks/${task.id}/edit${search}`);
    }
  };

  // Frontend-native CSV export (contract §4.6)
  const handleExportCsv = () => {
    if (!activeTask || !activeStats) return;
    const headers = [
      'class_id',
      lang === 'en' ? 'class_name' : '地物类别',
      lang === 'en' ? 'polygon_count' : '图斑数',
      lang === 'en' ? 'area_mu' : '面积(亩)',
      lang === 'en' ? 'area_m2' : '面积(m²)',
      lang === 'en' ? 'ratio_percent' : '面积占比(%)',
    ];
    const rows = activeStats.items.map((item) => [
      item.class_id,
      classLabel(item.class_id),
      item.polygon_count,
      item.area_mu.toFixed(4),
      item.area_m2.toFixed(2),
      (item.ratio * 100).toFixed(2),
    ]);
    rows.push([
      'TOTAL',
      lang === 'en' ? 'Total' : '合计',
      summaryMetrics.totalPolygons,
      activeStats.total_area_mu.toFixed(4),
      activeStats.total_area_m2.toFixed(2),
      activeStats.total_area_m2 > 0 ? '100.00' : '0.00',
    ]);
    const csv =
      '\uFEFF' +
      [headers, ...rows].map((line) => line.map(escapeCsvCell).join(',')).join('\r\n');
    triggerDownload(
      new Blob([csv], { type: 'text/csv;charset=utf-8;' }),
      `${exportName}_v${activeStats.version}_stats.csv`,
    );
    pushToast(
      'success',
      lang === 'en' ? 'CSV table exported' : '已导出 CSV 面积统计表',
      lang === 'en'
        ? 'Generated directly in browser (UTF-8 BOM, Excel compatible).'
        : '前端即时生成（UTF-8 BOM 编码，可直接用 Excel 打开）。',
    );
  };

  const handleExportCompareCsv = () => {
    if (compareRows.length === 0) return;
    const headers = [
      lang === 'en' ? 'task_name' : '调查测区',
      lang === 'en' ? 'status' : '状态',
      lang === 'en' ? 'version' : '版本',
      lang === 'en' ? 'total_mu' : '总面积(亩)',
      lang === 'en' ? 'total_m2' : '总面积(m²)',
      ...ALL_CLASS_IDS.map((cid) => `${classLabel(cid)}(${t('unit_mu')})`),
    ];
    const rows = compareRows.map(({ task, stats }) => [
      task.name,
      statusLabel(task.status),
      `v${stats.version}`,
      stats.total_area_mu.toFixed(2),
      stats.total_area_m2.toFixed(2),
      ...ALL_CLASS_IDS.map((cid) => {
        const it = stats.items.find((i) => i.class_id === cid);
        return (it?.area_mu ?? 0).toFixed(2);
      }),
    ]);
    const csv =
      '\uFEFF' +
      [headers, ...rows].map((line) => line.map(escapeCsvCell).join(',')).join('\r\n');
    triggerDownload(
      new Blob([csv], { type: 'text/csv;charset=utf-8;' }),
      `LAI-LCS_multi_area_summary.csv`,
    );
    pushToast(
      'success',
      lang === 'en' ? 'Cross-area summary CSV exported' : '已导出跨测区汇总 CSV',
    );
  };

  // Frontend-native PNG chart export (contract §4.6 via ECharts getDataURL)
  const handleExportChartPng = (target: 'bar' | 'pie' | 'compare') => {
    if (target !== 'compare' && !activeStats) return;
    const instance =
      target === 'bar'
        ? barChartRef.current
        : target === 'pie'
          ? pieChartRef.current
          : compareChartRef.current;
    if (!instance) return;
    const dataUrl = instance.getDataURL({
      type: 'png',
      pixelRatio: 2,
      backgroundColor: chartTheme().surface,
    });
    const base =
      target === 'compare'
        ? 'LAI-LCS_cross_area_comparison'
        : `${exportName}_v${activeStats?.version ?? 0}_${target}`;
    downloadDataUrl(dataUrl, `${base}.png`);
    pushToast(
      'success',
      lang === 'en' ? 'Chart PNG exported' : '已导出高清图表 PNG',
      lang === 'en' ? 'Rendered via ECharts at 2x DPI.' : '前端 ECharts 2 倍分辨率即时渲染导出。',
    );
  };

  // Backend-contract GIS vector export (contract §4.7)
  const handleExportVector = async (format: ExportFormat) => {
    if (!activeTask || scopedExportBlocked) return;
    setExportingFormat(format);
    try {
      const result = await exportApi.downloadVector(activeTask.id, {
        format,
        crs: USE_MOCK || format === 'shapefile' ? exportCrs : 'EPSG:4326',
        version: activeStats?.version,
        ...(activeImage ? { image_id: activeImage.id } : {}),
      });
      const extension = format === 'shapefile' ? 'zip' : format;
      triggerDownload(result.blob, activeImage ? `${exportName}_v${activeStats?.version}.${extension}` : result.filename);
      pushToast(
        'success',
        lang === 'en' ? `Exported ${result.filename}` : `已导出 ${result.filename}`,
        result.isMock
          ? lang === 'en'
            ? 'Mock vector demo export (contract schema fields). Switches to backend stream when USE_MOCK=false.'
            : 'Mock 演示导出（严格遵循契约属性短字段）；切换 USE_MOCK=false 后自动调用后端流式导出。'
          : lang === 'en'
            ? 'Downloaded from backend GIS export service.'
            : '已从后端 GIS 导出接口下载完成。',
      );
    } catch (err) {
      if (err instanceof ApiError) {
        pushToast(err.status === 501 ? 'info' : 'error', err.message);
      } else {
        pushToast(
          'error',
          lang === 'en' ? 'Export failed' : '导出失败',
          err instanceof Error ? err.message : undefined,
        );
      }
    } finally {
      setExportingFormat(null);
    }
  };

  const kmlCrsInvalid = USE_MOCK && exportCrs === 'EPSG:4526';

  return (
    <div className="mx-auto max-w-[1440px] px-4 py-6 lg:px-6">
      {/* Header row */}
      <div className="mb-5 flex flex-wrap items-end justify-between gap-4 border-b border-line pb-4">
        <div>
          <h1 className="text-[20px] font-semibold tracking-tight text-ink">
            {t('stats_title')}
          </h1>
          <p className="mt-1 text-[12.5px] text-ink-3">{t('stats_subtitle')}</p>
        </div>

        <div className="flex flex-wrap items-center gap-2.5">
          {/* View mode switch */}
          {analyzableTasks.length > 1 && (
            <div className="flex items-center rounded border border-line bg-surface p-0.5 text-[12px]">
              <button
                type="button"
                onClick={() => setViewMode('single')}
                className={`flex items-center gap-1.5 rounded px-2.5 py-1 font-medium transition-colors ${
                  viewMode === 'single'
                    ? 'bg-accent text-on-accent'
                    : 'text-ink-2 hover:text-ink'
                }`}
              >
                <BarChart3 className="h-3.5 w-3.5" />
                {t('scope_overview')}
              </button>
              <button
                type="button"
                onClick={() => setViewMode('compare')}
                className={`flex items-center gap-1.5 rounded px-2.5 py-1 font-medium transition-colors ${
                  viewMode === 'compare'
                    ? 'bg-accent text-on-accent'
                    : 'text-ink-2 hover:text-ink'
                }`}
              >
                <FileStack className="h-3.5 w-3.5" />
                {t('scope_compare')} ({analyzableTasks.length})
              </button>
            </div>
          )}

          {/* Unit switch */}
          <div className="flex items-center rounded border border-line bg-surface p-0.5 text-[12px]">
            <button
              type="button"
              onClick={() => setUnit('mu')}
              className={`rounded px-2.5 py-1 font-medium transition-colors ${
                unit === 'mu' ? 'bg-accent text-on-accent' : 'text-ink-2 hover:text-ink'
              }`}
            >
              {t('unit_mu')}
            </button>
            <button
              type="button"
              onClick={() => setUnit('m2')}
              className={`rounded px-2.5 py-1 font-medium transition-colors ${
                unit === 'm2' ? 'bg-accent text-on-accent' : 'text-ink-2 hover:text-ink'
              }`}
            >
              {t('unit_m2')}
            </button>
          </div>
        </div>
      </div>

      {/* Empty state if user has no segmented tasks */}
      {!tasksQuery.isLoading && analyzableTasks.length === 0 && (USE_MOCK || !routeTaskId) && (
        <div className="rounded border border-line bg-surface px-6 py-14 text-center">
          <PieChart className="mx-auto mb-3 h-8 w-8 text-ink-3" />
          <p className="text-[15px] font-medium text-ink">{t('no_stats_tasks')}</p>
          <p className="mt-1.5 text-[12.5px] text-ink-3">{t('no_stats_tasks_hint')}</p>
          <button
            type="button"
            onClick={() =>
              navigate(
                user?.role === 'admin'
                  ? '/archive'
                  : user?.role === 'reviewer'
                    ? '/reviews'
                    : '/tasks',
              )
            }
            className="mt-5 inline-flex items-center gap-1.5 rounded bg-accent px-4 py-2 text-[12.5px] font-medium text-on-accent hover:bg-accent-hover"
          >
            {user?.role === 'admin'
              ? t('nav_archive')
              : user?.role === 'reviewer'
                ? t('back_to_reviews')
                : t('back_to_tasks')}
          </button>
        </div>
      )}

      {/* Single-area analysis */}
      {viewMode === 'single' && useLandCoverTask && activeTask && (
        <div className="space-y-5">
          {/* Task selector bar */}
          <div className="flex flex-wrap items-center justify-between gap-3 rounded border border-line bg-surface px-4 py-3">
            <div className="flex flex-wrap items-center gap-3">
              <label
                htmlFor="stats-task-select"
                className="text-[12px] font-medium text-ink-3"
              >
                {t('select_task_label')}
              </label>
              <select
                id="stats-task-select"
                value={activeTask.id}
                onChange={(e) => handleSelectTask(e.target.value)}
                className="h-8 min-w-[260px] max-w-[440px] rounded border border-line bg-subtle px-2.5 text-[13px] font-medium leading-normal text-ink focus:border-accent focus:outline-none"
              >
                {analyzableTasks.map((task) => (
                  <option key={task.id} value={task.id}>
                    {task.name} · v{task.current_version} ({statusLabel(task.status)})
                  </option>
                ))}
              </select>

              {!USE_MOCK && <div className="flex min-w-0 max-w-full flex-wrap items-center gap-2">
                <label htmlFor="stats-image-select" className="text-[12px] font-medium text-ink-3">
                  {lang === 'en' ? 'Imagery scope' : '统计影像'}
                </label>
                <select id="stats-image-select" value={requestedImageId} onChange={(event) => handleSelectImage(event.target.value)}
                  className="h-8 w-full min-w-0 max-w-[260px] rounded border border-line bg-subtle px-2.5 text-[13px] text-ink focus:border-accent focus:outline-none sm:w-auto">
                  <option value="">{lang === 'en' ? 'Whole task' : '任务总览（全部影像）'}</option>
                  {requestedImageId && !activeImage && <option value={requestedImageId} disabled>
                    {imagesQuery.isPending ? (lang === 'en' ? 'Loading imagery…' : '正在读取影像…')
                      : (lang === 'en' ? 'Image unavailable' : '所选影像不可用')}
                  </option>}
                  {imagesQuery.data?.items.map((image) => <option key={image.id} value={image.id}>{image.filename}</option>)}
                </select>
              </div>}

              <span
                className={`inline-flex items-center gap-1 text-[12px] font-medium ${TASK_STATUS_META[activeTask.status].textClass}`}
              >
                <span>{TASK_STATUS_META[activeTask.status].glyph}</span>
                <span>{statusLabel(activeTask.status)}</span>
              </span>
              <span className="font-mono text-[11.5px] text-ink-3">
                v{activeTask.current_version}{!requestedImageId && ` · ${activeTask.image_count} ${t('scenes_unit')}`}
              </span>
            </div>

            <button
              type="button"
              onClick={() => handleOpenInMap(activeTask, activeImage?.id)}
              disabled={Boolean(requestedImageId && !activeImage)}
              className="inline-flex h-8 items-center gap-1.5 rounded border border-line bg-surface px-3 text-[12px] font-medium text-ink-2 hover:border-line-strong hover:bg-subtle disabled:opacity-50"
            >
              <MapIcon className="h-3.5 w-3.5 text-accent-ink" />
              {t('open_in_map')}
            </button>
          </div>

          <SurveyToolsNav task={activeTask} />

          {imagesQuery.isError && !USE_MOCK && <p role="alert" className="text-sm text-danger">
            {lang === 'en' ? 'Unable to load imagery.' : '影像列表读取失败。'}{' '}
            <button type="button" className="underline" onClick={() => void imagesQuery.refetch()}>{lang === 'en' ? 'Retry' : '重试'}</button>
          </p>}
          {missingImage && <p role="alert" className="text-sm text-danger">
            {lang === 'en' ? 'The requested image is not available in this task.' : '该任务下没有这张影像。'}{' '}
            <button type="button" className="underline" onClick={() => handleSelectImage('')}>{lang === 'en' ? 'Show whole task' : '返回任务总览'}</button>
          </p>}
          {statsQuery.isLoading && <p role="status" className="text-sm text-ink-2">{lang === 'en' ? 'Loading statistics…' : '正在读取面积统计…'}</p>}
          {statsQuery.isError && <p role="alert" className="text-sm text-danger">{statsQuery.error.message}</p>}

          {/* 4-column hairline KPI strip */}
          <div className="grid grid-cols-2 divide-y divide-line rounded border border-line bg-surface sm:grid-cols-4 sm:divide-x sm:divide-y-0">
            <div className="px-4 py-3.5">
              <div className="text-[11.5px] text-ink-3">{t('total_area_mu')}</div>
              <div className="mt-1 font-mono text-[22px] font-semibold tabular-nums text-ink">
                {activeStats ? formatAreaMu(activeStats.total_area_mu) : '—'}
              </div>
              <div className="mt-0.5 text-[11px] text-ink-3">
                {USE_MOCK
                  ? lang === 'en'
                    ? 'Demo area (Mock API)'
                    : '演示面积（Mock API）'
                  : lang === 'en'
                    ? 'WGS84 ellipsoidal area'
                    : 'WGS84 椭球面积'}
              </div>
            </div>

            <div className="px-4 py-3.5">
              <div className="text-[11.5px] text-ink-3">{t('total_area_m2')}</div>
              <div className="mt-1 font-mono text-[22px] font-semibold tabular-nums text-ink">
                {activeStats ? formatAreaM2(activeStats.total_area_m2) : '—'}
              </div>
              <div className="mt-0.5 font-mono text-[11px] text-ink-3">
                1 亩 ≈ 666.67 m²
              </div>
            </div>

            <div className="px-4 py-3.5">
              <div className="text-[11.5px] text-ink-3">{t('total_polygons')}</div>
              <div className="mt-1 font-mono text-[22px] font-semibold tabular-nums text-ink">
                {activeStats ? summaryMetrics.totalPolygons : '—'}
              </div>
              <div className="mt-0.5 text-[11px] text-ink-3">
                {activeImage ? (lang === 'en' ? `Image polygons · v${activeTask.current_version}` : `单景图斑 · v${activeTask.current_version}`) : lang === 'en'
                  ? `Snapshot v${activeTask.current_version}`
                  : `当前版本 v${activeTask.current_version} 全量矢量`}
              </div>
            </div>

            <div className="px-4 py-3.5">
              <div className="text-[11.5px] text-ink-3">{t('dominant_class')}</div>
              <div className="mt-1 flex items-center gap-2 text-[19px] font-semibold text-ink">
                {summaryMetrics.dominantItem ? (
                  <>
                    <span
                      className="inline-block h-3.5 w-3.5 shrink-0 rounded-[2px] border border-line-strong"
                      style={{
                        backgroundColor: LAND_COVER_MAP[summaryMetrics.dominantItem.class_id].color,
                      }}
                    />
                    <span>{classLabel(summaryMetrics.dominantItem.class_id)}</span>
                    <span className="font-mono text-[13px] font-normal text-ink-3">
                      {formatPercent(summaryMetrics.dominantItem.ratio)}
                    </span>
                  </>
                ) : (
                  '—'
                )}
              </div>
              <div className="mt-0.5 text-[11px] text-ink-3">
                {summaryMetrics.dominantItem
                  ? `${formatAreaMu(summaryMetrics.dominantItem.area_mu)} ${t('unit_mu')}`
                  : '—'}
              </div>
            </div>
          </div>

          {/* Charts row */}
          <div className="grid grid-cols-1 gap-5 lg:grid-cols-12">
            <section className="rounded border border-line bg-surface p-4 lg:col-span-7">
              <div className="mb-2 flex items-center justify-between gap-2">
                <div>
                  <h2 className="text-[14px] font-semibold text-ink">
                    {t('chart_bar_title')}
                  </h2>
                  <p className="text-[11.5px] text-ink-3">
                    {lang === 'en'
                      ? `Unit: ${unit === 'mu' ? 'Mu' : 'm²'} · Version v${activeTask.current_version}`
                      : `单位：${unit === 'mu' ? '亩' : '平方米'} · 版本 v${activeTask.current_version}`}
                  </p>
                </div>
                <button
                  type="button"
                  disabled={!activeStats}
                  onClick={() => handleExportChartPng('bar')}
                  className="inline-flex h-7 items-center gap-1.5 rounded border border-line bg-surface px-2.5 text-[11.5px] font-medium text-ink-2 hover:bg-subtle"
                >
                  <ImageDown className="h-3.5 w-3.5 text-ink-3" />
                  {t('export_png')}
                </button>
              </div>
              <div ref={barChartElRef} className="h-[290px] w-full" />
            </section>

            <section className="rounded border border-line bg-surface p-4 lg:col-span-5">
              <div className="mb-2 flex items-center justify-between gap-2">
                <div>
                  <h2 className="text-[14px] font-semibold text-ink">
                    {t('chart_pie_title')}
                  </h2>
                  <p className="text-[11.5px] text-ink-3">
                    {lang === 'en' ? 'Share by land-cover class (1..7)' : '7 类地表覆盖面积构成比例'}
                  </p>
                </div>
                <button
                  type="button"
                  disabled={!activeStats}
                  onClick={() => handleExportChartPng('pie')}
                  className="inline-flex h-7 items-center gap-1.5 rounded border border-line bg-surface px-2.5 text-[11.5px] font-medium text-ink-2 hover:bg-subtle"
                >
                  <ImageDown className="h-3.5 w-3.5 text-ink-3" />
                  {t('export_png')}
                </button>
              </div>
              <div ref={pieChartElRef} className="h-[290px] w-full" />
            </section>
          </div>

          {/* Bottom row: 7-class table + One-click Export Console */}
          <div className="grid grid-cols-1 gap-5 lg:grid-cols-12">
            {/* Table */}
            <section className="overflow-hidden rounded border border-line bg-surface lg:col-span-7">
              <div className="flex items-center justify-between border-b border-line px-4 py-3">
                <div className="flex items-center gap-2">
                  <Layers className="h-4 w-4 text-accent-ink" />
                  <h2 className="text-[14px] font-semibold text-ink">
                    {lang === 'en' ? '7-Class Area Ledger' : '7 类地表覆盖面积明细表'}
                  </h2>
                </div>
                <button
                  type="button"
                  onClick={handleExportCsv}
                  disabled={!activeStats}
                  className="inline-flex h-7 items-center gap-1.5 rounded border border-line bg-surface px-2.5 text-[11.5px] font-medium text-ink-2 hover:bg-subtle disabled:opacity-50"
                >
                  <FileSpreadsheet className="h-3.5 w-3.5 text-success" />
                  {t('export_csv')}
                </button>
              </div>

              <div className="overflow-x-auto">
                <table className="w-full border-collapse text-left text-[12.5px]">
                  <thead>
                    <tr className="border-b border-line bg-subtle text-[11.5px] text-ink-3">
                      <th className="px-4 py-2.5 font-medium">{t('col_class')}</th>
                      <th className="px-3 py-2.5 text-right font-medium">{t('col_count')}</th>
                      <th className="px-3 py-2.5 text-right font-medium">{t('col_area_mu')}</th>
                      <th className="px-3 py-2.5 text-right font-medium">{t('col_area_m2')}</th>
                      <th className="px-4 py-2.5 font-medium">{t('col_ratio')}</th>
                    </tr>
                  </thead>
                  <tbody className="divide-y divide-line">
                    {(activeStats?.items ?? []).map((item) => {
                      const meta = LAND_COVER_MAP[item.class_id];
                      return (
                        <tr key={item.class_id} className="hover:bg-subtle/70">
                          <td className="px-4 py-2.5">
                            <div className="flex items-center gap-2">
                              <span
                                className="inline-block h-3 w-3 shrink-0 rounded-[2px] border border-line-strong"
                                style={{ backgroundColor: meta.color }}
                              />
                              <span className="font-medium text-ink">
                                {classLabel(item.class_id)}
                              </span>
                              <span className="font-mono text-[10.5px] text-ink-3">
                                #{item.class_id}
                              </span>
                            </div>
                          </td>
                          <td className="px-3 py-2.5 text-right font-mono tabular-nums text-ink-2">
                            {item.polygon_count}
                          </td>
                          <td className="px-3 py-2.5 text-right font-mono tabular-nums text-ink">
                            {formatAreaMu(item.area_mu)}
                          </td>
                          <td className="px-3 py-2.5 text-right font-mono tabular-nums text-ink-2">
                            {formatAreaM2(item.area_m2)}
                          </td>
                          <td className="px-4 py-2.5">
                            <div className="flex items-center gap-2">
                              <div className="h-1.5 w-24 overflow-hidden rounded-full bg-inset">
                                <div
                                  className="h-full rounded-full"
                                  style={{
                                    width: `${Math.min(100, item.ratio * 100)}%`,
                                    backgroundColor: meta.color,
                                  }}
                                />
                              </div>
                              <span className="w-11 text-right font-mono text-[11.5px] tabular-nums text-ink-2">
                                {formatPercent(item.ratio)}
                              </span>
                            </div>
                          </td>
                        </tr>
                      );
                    })}
                  </tbody>
                  {activeStats && (
                    <tfoot>
                      <tr className="border-t border-line bg-subtle font-semibold text-ink">
                        <td className="px-4 py-2.5">{lang === 'en' ? 'Total' : '合计'}</td>
                        <td className="px-3 py-2.5 text-right font-mono tabular-nums">
                          {summaryMetrics.totalPolygons}
                        </td>
                        <td className="px-3 py-2.5 text-right font-mono tabular-nums">
                          {formatAreaMu(activeStats.total_area_mu)}
                        </td>
                        <td className="px-3 py-2.5 text-right font-mono tabular-nums">
                          {formatAreaM2(activeStats.total_area_m2)}
                        </td>
                        <td className="px-4 py-2.5 font-mono text-[11.5px] tabular-nums">
                          {formatPercent(activeStats.total_area_m2 > 0 ? 1 : 0)}
                        </td>
                      </tr>
                    </tfoot>
                  )}
                </table>
              </div>
            </section>

            {/* One-Click Export Panel (explicitly showing frontend vs backend responsibilities) */}
            <section className="rounded border border-line bg-surface p-4 lg:col-span-5">
              <div className="mb-3 flex items-center justify-between border-b border-line pb-2.5">
                <div className="flex items-center gap-2">
                  <Download className="h-4 w-4 text-accent-ink" />
                  <h2 className="text-[14px] font-semibold text-ink">
                    {t('export_section_title')}
                  </h2>
                </div>
                <span className="font-mono text-[11px] text-ink-3">
                  v{activeTask.current_version}
                </span>
              </div>

              {/* Part 1: Frontend-native exports */}
              <div className="mb-4">
                <div className="mb-2 flex items-center gap-1.5 text-[11.5px] font-medium text-ink-2">
                  <FileSpreadsheet className="h-3.5 w-3.5 text-success" />
                  <span>{t('export_frontend_label')}</span>
                </div>
                <div className="grid grid-cols-1 gap-2 sm:grid-cols-3">
                  <button
                    type="button"
                    onClick={handleExportCsv}
                    disabled={!activeStats}
                    className="flex items-center justify-center gap-1.5 rounded border border-line bg-subtle px-3 py-2 text-[12px] font-medium text-ink hover:border-accent hover:bg-raised disabled:opacity-50"
                  >
                    <FileSpreadsheet className="h-3.5 w-3.5 text-success" />
                    <span>CSV</span>
                  </button>
                  <button
                    type="button"
                    onClick={() => handleExportChartPng('bar')}
                    disabled={!activeStats}
                    className="flex items-center justify-center gap-1.5 rounded border border-line bg-subtle px-3 py-2 text-[12px] font-medium text-ink hover:border-accent hover:bg-raised disabled:opacity-50"
                  >
                    <ImageDown className="h-3.5 w-3.5 text-accent-ink" />
                    <span>{lang === 'en' ? 'Bar PNG' : '柱状图 PNG'}</span>
                  </button>
                  <button
                    type="button"
                    onClick={() => handleExportChartPng('pie')}
                    disabled={!activeStats}
                    className="flex items-center justify-center gap-1.5 rounded border border-line bg-subtle px-3 py-2 text-[12px] font-medium text-ink hover:border-accent hover:bg-raised disabled:opacity-50"
                  >
                    <ImageDown className="h-3.5 w-3.5 text-accent-ink" />
                    <span>{lang === 'en' ? 'Donut PNG' : '占比图 PNG'}</span>
                  </button>
                </div>
              </div>

              {/* Part 2: Backend GIS Vector Deliverables */}
              <div className="border-t border-line pt-3.5">
                <div className="mb-2.5 flex items-center gap-1.5 text-[11.5px] font-medium text-ink-2">
                  <Server className="h-3.5 w-3.5 text-accent-ink" />
                  <span>{t('export_backend_label')}</span>
                </div>

                {/* CRS selector */}
                <div className="mb-3 flex items-center justify-between gap-2 rounded border border-line bg-subtle px-3 py-2">
                  <label
                    htmlFor="export-crs-select"
                    className="flex items-center gap-1.5 text-[12px] text-ink-2"
                  >
                    <Globe className="h-3.5 w-3.5 text-ink-3" />
                    <span>
                      {USE_MOCK ? t('export_crs') : lang === 'en' ? 'Shapefile CRS' : 'Shapefile 坐标系'}
                    </span>
                  </label>
                  <select
                    id="export-crs-select"
                    value={exportCrs}
                    onChange={(e) => setExportCrs(e.target.value as ExportCrs)}
                    className="h-7 rounded border border-line bg-surface px-2 font-mono text-[11.5px] leading-normal text-ink focus:border-accent focus:outline-none"
                  >
                    <option value="EPSG:4326">EPSG:4326 (WGS84)</option>
                    <option value="EPSG:4526">EPSG:4526 (CGCS2000 3°)</option>
                  </select>
                </div>

                <div className="space-y-2">
                  <button
                    type="button"
                    disabled={exportingFormat !== null || scopedExportBlocked}
                    onClick={() => handleExportVector('geojson')}
                    className="flex w-full items-center justify-between rounded bg-accent px-3.5 py-2.5 text-[12.5px] font-medium text-on-accent hover:bg-accent-hover disabled:opacity-60"
                  >
                    <span className="flex items-center gap-2">
                      <FileCode2 className="h-4 w-4" />
                      <span>{t('export_geojson')}</span>
                    </span>
                    <span className="font-mono text-[11px] opacity-80">.geojson</span>
                  </button>

                  <button
                    type="button"
                    disabled={exportingFormat !== null || kmlCrsInvalid || scopedExportBlocked}
                    onClick={() => handleExportVector('kml')}
                    className="flex w-full items-center justify-between rounded border border-line bg-surface px-3.5 py-2 text-[12.5px] font-medium text-ink hover:bg-subtle disabled:cursor-not-allowed disabled:opacity-50"
                  >
                    <span className="flex items-center gap-2">
                      <Globe className="h-4 w-4 text-accent-ink" />
                      <span>{t('export_kml')}</span>
                    </span>
                    <span className="font-mono text-[11px] text-ink-3">
                      {kmlCrsInvalid
                        ? lang === 'en'
                          ? 'EPSG:4326 only (422)'
                          : '仅支持 EPSG:4326'
                        : '.kml'}
                    </span>
                  </button>

                  <button
                    type="button"
                    disabled={exportingFormat !== null || scopedExportBlocked}
                    onClick={() => handleExportVector('shapefile')}
                    className="flex w-full items-center justify-between rounded border border-line bg-surface px-3.5 py-2 text-[12.5px] font-medium text-ink hover:bg-subtle disabled:opacity-60"
                  >
                    <span className="flex items-center gap-2">
                      <Download className="h-4 w-4 text-ink-3" />
                      <span>{t('export_shapefile')}</span>
                    </span>
                    <span className="font-mono text-[11px] text-ink-3">
                      {USE_MOCK
                        ? lang === 'en'
                          ? 'Backend GDAL'
                          : '需接入后端 GDAL'
                        : '.zip'}
                    </span>
                  </button>
                </div>

                <div className="mt-3 flex items-start gap-2 rounded border border-line bg-subtle px-3 py-2 text-[11px] leading-relaxed text-ink-3">
                  <AlertCircle className="mt-0.5 h-3.5 w-3.5 shrink-0 text-ink-3" />
                  <div>
                    {!USE_MOCK ? (
                      lang === 'en'
                        ? 'GeoJSON and KML use WGS84 (EPSG:4326).'
                        : 'GeoJSON 和 KML 使用 WGS84（EPSG:4326）。'
                    ) : lang === 'en' ? (
                      <>
                        Contract §4.7 fields:{' '}
                        <span className="font-mono">
                          poly_id, cls_id, cls_name, conf, source, area_m2
                        </span>
                        . CSV & PNG are generated locally; vector files call backend{' '}
                        <span className="font-mono">GET /tasks/{'{id}'}/export</span> (Mock supports
                        EPSG:4326 GeoJSON/KML preview).
                      </>
                    ) : (
                      <>
                        按接口契约 §4.6–4.7：CSV 与 PNG 图表由前端一键生成；GeoJSON / KML /
                        Shapefile 由后端 <span className="font-mono">GET /tasks/{'{id}'}/export</span>{' '}
                        流式打包（Mock 模式已提供 EPSG:4326 GeoJSON/KML 实测下载，Shapefile 与
                        CGCS2000 投影需后端 GDAL 引擎）。
                      </>
                    )}
                  </div>
                </div>
              </div>
            </section>
          </div>
        </div>
      )}

      {!USE_MOCK && viewMode === 'single' && (
        buildingTask ? (!requestedImageId || activeImage) && <BuildingStatsPanel task={buildingTask} imageId={activeImage?.id} />
          : routeTaskId && <p role={requestedTask.isError ? 'alert' : 'status'} className="text-sm text-ink-2">
            {requestedTask.error?.message ?? (lang === 'en' ? 'Loading the selected task…' : '正在读取所选任务…')}
          </p>
      )}

      {/* Cross-area comparison view */}
      {viewMode === 'compare' && analyzableTasks.length > 0 && (
        <div className="space-y-5">
          <section className="rounded border border-line bg-surface p-4">
            <div className="mb-3 flex flex-wrap items-center justify-between gap-2">
              <div>
                <h2 className="text-[14px] font-semibold text-ink">
                  {lang === 'en'
                    ? 'Cross-Area Land Cover Comparison'
                    : '可见测区 7 类地表覆盖对比'}
                </h2>
                <p className="text-[11.5px] text-ink-3">
                  {lang === 'en'
                    ? `Aggregating ${compareRows.length} segmented tasks accessible to your role`
                    : `汇总当前角色可见的 ${compareRows.length} 个已分割测区（待审核 / 已完成）`}
                </p>
              </div>
              <div className="flex items-center gap-2">
                <button
                  type="button"
                  onClick={handleExportCompareCsv}
                  className="inline-flex h-7 items-center gap-1.5 rounded border border-line bg-surface px-2.5 text-[11.5px] font-medium text-ink-2 hover:bg-subtle"
                >
                  <FileSpreadsheet className="h-3.5 w-3.5 text-success" />
                  {lang === 'en' ? 'Summary CSV' : '导出汇总 CSV'}
                </button>
                <button
                  type="button"
                  onClick={() => handleExportChartPng('compare')}
                  className="inline-flex h-7 items-center gap-1.5 rounded border border-line bg-surface px-2.5 text-[11.5px] font-medium text-ink-2 hover:bg-subtle"
                >
                  <ImageDown className="h-3.5 w-3.5 text-ink-3" />
                  {t('export_png')}
                </button>
              </div>
            </div>
            <div className="mb-2 flex flex-wrap items-center gap-x-3 gap-y-2">
              <div
                role="group"
                aria-label={lang === 'en' ? 'Comparison metric' : '对比指标'}
                className="inline-flex items-center rounded border border-line bg-subtle p-0.5 text-[12px]"
              >
                {(['share', 'area'] as const).map((metric) => (
                  <button
                    key={metric}
                    type="button"
                    aria-pressed={compareMetric === metric}
                    onClick={() => setCompareMetric(metric)}
                    className={`rounded px-2.5 py-1 font-medium transition-colors ${
                      compareMetric === metric ? 'bg-accent text-on-accent' : 'text-ink-2 hover:text-ink'
                    }`}
                  >
                    {metric === 'share'
                      ? (lang === 'en' ? 'Land cover share' : '覆盖占比')
                      : (lang === 'en' ? 'Actual area' : '实际面积')}
                  </button>
                ))}
              </div>
              {compareMetric === 'share' && (
                <p className="text-[11.5px] text-ink-3">
                  {lang === 'en'
                    ? 'Shares use each survey area as the denominator. Hover for actual areas.'
                    : '按各测区自身面积计算占比，悬停可查看实际面积。'}
                </p>
              )}
            </div>
            <div className="overflow-x-auto">
              <div
                ref={compareChartElRef}
                className="h-[320px] w-full"
                style={{
                  minWidth: COMPARE_GRID_LEFT + COMPARE_GRID_RIGHT + compareRows.length * COMPARE_CATEGORY_WIDTH,
                }}
              />
            </div>
          </section>

          <section className="overflow-hidden rounded border border-line bg-surface">
            <div className="overflow-x-auto">
              <table className="w-full border-collapse text-left text-[12.5px]">
                <thead>
                  <tr className="border-b border-line bg-subtle text-[11.5px] text-ink-3">
                    <th className="px-4 py-2.5 font-medium">{t('col_task')}</th>
                    <th className="px-3 py-2.5 font-medium">{t('col_status')}</th>
                    <th className="px-3 py-2.5 text-right font-medium">{t('col_version')}</th>
                    <th className="px-3 py-2.5 text-right font-medium">{t('col_area_mu')}</th>
                    <th className="px-3 py-2.5 font-medium">{t('dominant_class')}</th>
                    <th className="px-4 py-2.5 text-right font-medium">{t('col_action')}</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-line">
                  {compareRows.map(({ task, stats }) => {
                    const dom = [...stats.items].sort((a, b) => b.area_m2 - a.area_m2)[0];
                    return (
                      <tr key={task.id} className="hover:bg-subtle/70">
                        <td className="px-4 py-3 font-medium text-ink">{task.name}</td>
                        <td className="px-3 py-3">
                          <span
                            className={`inline-flex items-center gap-1 text-[12px] font-medium ${TASK_STATUS_META[task.status].textClass}`}
                          >
                            <span>{TASK_STATUS_META[task.status].glyph}</span>
                            <span>{statusLabel(task.status)}</span>
                          </span>
                        </td>
                        <td className="px-3 py-3 text-right font-mono text-ink-2">
                          v{stats.version}
                        </td>
                        <td className="px-3 py-3 text-right font-mono font-medium tabular-nums text-ink">
                          {formatAreaMu(stats.total_area_mu)}
                        </td>
                        <td className="px-3 py-3">
                          {dom ? (
                            <span className="inline-flex items-center gap-1.5 text-[12px] text-ink-2">
                              <span
                                className="inline-block h-2.5 w-2.5 rounded-[2px]"
                                style={{ backgroundColor: LAND_COVER_MAP[dom.class_id].color }}
                              />
                              {classLabel(dom.class_id)} ({formatPercent(dom.ratio)})
                            </span>
                          ) : (
                            '—'
                          )}
                        </td>
                        <td className="px-4 py-3 text-right">
                          <div className="inline-flex items-center gap-2">
                            <button
                              type="button"
                              onClick={() => {
                                handleSelectTask(task.id);
                                setViewMode('single');
                              }}
                              className="rounded border border-line px-2.5 py-1 text-[11.5px] font-medium text-ink-2 hover:bg-inset"
                            >
                              {lang === 'en' ? 'Details & Export' : '明细与导出'}
                            </button>
                            <button
                              type="button"
                              onClick={() => handleOpenInMap(task)}
                              className="rounded bg-accent px-2.5 py-1 text-[11.5px] font-medium text-on-accent hover:bg-accent-hover"
                            >
                              {t('open_in_map')}
                            </button>
                          </div>
                        </td>
                      </tr>
                    );
                  })}
                </tbody>
              </table>
            </div>
          </section>
        </div>
      )}
    </div>
  );
}
