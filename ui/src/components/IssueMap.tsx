import { useEffect, useRef } from 'react';
import type { Issue } from '../types';

/**
 * Renders issues on a Mapbox map. Only the restricted public token (VITE_MAPBOX_PUBLIC_TOKEN)
 * reaches the browser. Without a token the list is the fallback and the map is simply absent.
 */
export function IssueMap({ issues }: { issues: Issue[] }) {
  const container = useRef<HTMLDivElement>(null);
  const token = import.meta.env.VITE_MAPBOX_PUBLIC_TOKEN;

  useEffect(() => {
    if (!token || !container.current || typeof window.WebGLRenderingContext === 'undefined') return;
    let map: { remove: () => void } | undefined;
    let cancelled = false;
    void import('mapbox-gl').then(({ default: mapboxgl }) => {
      if (cancelled || !container.current) return;
      mapboxgl.accessToken = token;
      const first = issues[0];
      const created = new mapboxgl.Map({
        container: container.current,
        style: 'mapbox://styles/mapbox/streets-v12',
        center: first ? [first.longitude, first.latitude] : [-98.5, 39.8],
        zoom: first ? 11 : 3,
      });
      for (const issue of issues) {
        new mapboxgl.Marker({ color: issue.escalated ? '#c00' : '#36c' })
          .setLngLat([issue.longitude, issue.latitude])
          .setPopup(
            new mapboxgl.Popup().setText(`${issue.issue_type}: ${issue.priority_score.toFixed(1)}`),
          )
          .addTo(created);
      }
      map = created;
    });
    return () => {
      cancelled = true;
      map?.remove();
    };
  }, [issues, token]);

  if (!token)
    return <p>The map is unavailable in this environment; the list below has every issue.</p>;
  return <div ref={container} role="region" aria-label="Issue map" style={{ height: 320 }} />;
}
