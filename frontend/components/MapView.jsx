"use client";
import { useEffect, useRef } from "react";
import maplibregl from "maplibre-gl";
import { useAuth } from "@/lib/auth";

const OFFLINE = { version: 8, sources: {}, layers: [{ id: 'background', type: 'background', paint: { 'background-color': '#eef3f7' } }] };

const STYLE = {
  version: 8,
  sources: { osm: { type: "raster", tiles: ["https://tile.openstreetmap.org/{z}/{x}/{y}.png"], tileSize: 256, maxzoom: 19, attribution: "© OpenStreetMap contributors" } },
  layers: [{ id: "osm", type: "raster", source: "osm" }],
};
const COLORS = { start: "#0F7A55", pickup: "#3452D9", delivery: "#A8530B", end: "#434D61", here: "#BA2F25" };

/** markers: [{lat,lng,label,kind}], lines: [{coords:[[lng,lat],..], color, dashed}] */
export default function MapView({ markers = [], lines = [], height = 360 }) {
  const el = useRef(null); const map = useRef(null);
  const { me } = useAuth();
  const offline = !me || Boolean(me.scenario);
  useEffect(() => {
    const m = new maplibregl.Map({ container: el.current, style: offline ? OFFLINE : STYLE, center: [106, 16], zoom: 4.5, attributionControl: offline ? false : { compact: true } });
    map.current = m;
    m.addControl(new maplibregl.NavigationControl({ showCompass: false }), "top-right");
    return () => m.remove();
  }, [offline]);
  useEffect(() => {
    const m = map.current; if (!m) return;
    const objs = [];
    const draw = () => {
      lines.forEach((l, i) => {
        const id = "ln" + i;
        if (m.getLayer(id)) m.removeLayer(id); if (m.getSource(id)) m.removeSource(id);
        m.addSource(id, { type: "geojson", data: { type: "Feature", geometry: { type: "LineString", coordinates: l.coords } } });
        m.addLayer({ id, type: "line", source: id, layout: { "line-cap": "round", "line-join": "round" }, paint: { "line-color": l.color || "#3452D9", "line-width": 3.5, "line-opacity": .9, ...(l.dashed ? { "line-dasharray": [2, 2] } : {}) } });
      });
      markers.forEach((k) => {
        const d = document.createElement("div");
        d.style.cssText = `width:26px;height:26px;border-radius:50%;background:${COLORS[k.kind] || COLORS.end};color:#fff;font:600 12px Inter,system-ui;display:grid;place-items:center;border:2px solid #fff;box-shadow:0 2px 6px rgba(0,0,0,.35)`;
        d.textContent = k.n ?? ""; d.title = k.label || "";
        objs.push(new maplibregl.Marker({ element: d }).setLngLat([k.lng, k.lat]).setPopup(new maplibregl.Popup({ offset: 16, closeButton: false }).setText(k.label || "")).addTo(m));
      });
      const pts = [...markers.map((k) => [k.lng, k.lat]), ...lines.flatMap((l) => l.coords)];
      if (pts.length) { const b = new maplibregl.LngLatBounds(pts[0], pts[0]); pts.forEach((p) => b.extend(p)); m.fitBounds(b, { padding: 56, maxZoom: 11, duration: 0 }); }
    };
    if (m.isStyleLoaded()) draw(); else m.once("idle", draw);
    return () => { m.off('idle', draw); objs.forEach((o) => o.remove()); lines.forEach((_, i) => { try { if (m.getLayer("ln" + i)) m.removeLayer("ln" + i); if (m.getSource("ln" + i)) m.removeSource("ln" + i); } catch {} }); };
  }, [offline, JSON.stringify(markers), JSON.stringify(lines)]); // eslint-disable-line
  return <>{offline && <p className="text-sm text-ink2">Sơ đồ ngoại tuyến · Không tải nền bản đồ bên ngoài.</p>}
    <div ref={el} style={{ height }} className="w-full rounded-xl overflow-hidden border border-line" /></>;
}
