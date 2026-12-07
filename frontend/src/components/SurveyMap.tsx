import { useEffect, useRef, useState, type ReactNode } from 'react';
import { Maximize2 } from 'lucide-react';
import { useQuery } from '@tanstack/react-query';
import { MapContainer, ImageOverlay, Rectangle, ScaleControl, useMap, useMapEvents } from 'react-leaflet';
import { geoJSON, type Map as LeafletMap } from 'leaflet';
import { imagesApi } from '../api/endpoints';
import type { Surface } from '../api/surveyTools';
import type { BBox, ImageItem, Task } from '../types/api';
import { bboxToLeafletBounds } from '../utils/geo';

function Scene({ image }: { image: ImageItem }) {
  const [url, setUrl] = useState('');
  useEffect(() => {
    let active = true;
    let loaded = '';
    imagesApi.getPreviewUrl(image).then((value) => {
      loaded = value;
      if (active) setUrl(value);
      else URL.revokeObjectURL(value);
    }).catch(() => { /* The footprint remains visible when a preview is unavailable. */ });
    return () => { active = false; if (loaded) URL.revokeObjectURL(loaded); };
  }, [image]);
  return <>
    {url && <ImageOverlay url={url} bounds={bboxToLeafletBounds(image.bbox)} opacity={0.85} />}
    <Rectangle bounds={bboxToLeafletBounds(image.bbox)} interactive={false} pathOptions={{ color: '#64748b', weight: 1, dashArray: '5 5', fill: false }} />
  </>;
}

function MapFocus({ focus }: { focus?: Surface }) {
  const map = useMap();
  useEffect(() => {
    if (focus) map.fitBounds(geoJSON(focus).getBounds(), { padding: [24,24], maxZoom: 21, animate: false });
  }, [focus, map]);
  return null;
}

function PlacePoint({ onPoint }: { onPoint: (point: [number, number]) => void }) {
  useMapEvents({ click: (event) => onPoint([event.latlng.lng, event.latlng.lat]) });
  return null;
}

export function SurveyMap({ task, children, onPoint, focus }: {
  task: Task; children: ReactNode; onPoint?: (point: [number, number]) => void; focus?: Surface;
}) {
  const mapRef = useRef<LeafletMap>(null);
  const images = useQuery({ queryKey: ['images', task.id], queryFn: () => imagesApi.list(task.id) });
  const bounds: BBox | undefined = task.bbox ?? images.data?.items[0]?.bbox;
  if (!bounds) return <p className="p-4 text-sm text-slate-600">尚无可定位的影像。</p>;
  return <div>
    {images.isError && <p role="alert">影像底图加载失败，可刷新重试。</p>}
    <div className="relative">
      <button type="button" className="survey-map-fit" onClick={() => mapRef.current?.fitBounds(bboxToLeafletBounds(bounds), { padding:[14,14], animate:false })}>
        <Maximize2 size={14}/>影像全幅
      </button>
    <MapContainer ref={mapRef} bounds={bboxToLeafletBounds(bounds)} boundsOptions={{ padding: [14,14], animate:false }} maxZoom={23}
      zoomSnap={0.25} zoomAnimation={false} fadeAnimation={false} markerZoomAnimation={false}
      doubleClickZoom={!onPoint} className="survey-imagery-map relative z-0 h-[410px] w-full rounded border border-slate-200"
      style={{ cursor: onPoint ? 'crosshair' : undefined }}>
      {images.data?.items.map((image) => <Scene key={image.id} image={image} />)}
      <ScaleControl imperial={false} />
      {children}
      {onPoint && <PlacePoint onPoint={onPoint} />}
      <MapFocus focus={focus} />
    </MapContainer>
    </div>
  </div>;
}
