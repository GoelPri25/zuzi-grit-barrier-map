"use client";

import "maplibre-gl/dist/maplibre-gl.css";

import { useEffect, useRef, useState } from "react";
import { createPortal } from "react-dom";
import { usePathname, useRouter } from "next/navigation";
import type { Map as MapLibreMap, Marker } from "maplibre-gl";

import type { MapFacility } from "@/lib/aggregate.ts";
import type { Country, Province } from "@/lib/schema.ts";
import type { Tier2Only } from "@/lib/tier2Only.ts";
import { COUNTRY_LABELS, FACILITY_TYPE_LABELS, FAILURE_LABELS, PROVINCE_LABELS } from "@/lib/labels.ts";
import { Count, countText } from "./Count";
import { LEVEL_TEXT } from "./levels";
import styles from "./FacilityMap.module.css";

/** Free, keyless vector tiles from OpenFreeMap (OpenStreetMap data). */
const STYLE_URL = "https://tiles.openfreemap.org/styles/positron";

/** Copied into public/ by scripts/copy-map-worker.ts before dev and build. */
const WORKER_URL = "/maplibre/maplibre-gl-worker.mjs";

type Bounds = [[number, number], [number, number]];
const COUNTRY_BOUNDS: Record<Country, Bounds> = {
  za: [
    [16.3, -35.0],
    [33.0, -22.0],
  ],
  nl: [
    [3.3, 50.7],
    [7.3, 53.6],
  ],
};

/**
 * Facility points are rounded town centres, so zooming further would suggest
 * a precision the data does not have.
 */
const MAX_ZOOM = 9;
const FACILITY_ZOOM = 8;

interface Props {
  facilities: Tier2Only<MapFacility>[];
  selectedId: string | null;
  /** When set, the map fits this province and dims facilities elsewhere. */
  province: Province | null;
  /** The country shown when nothing narrower is selected. */
  country: Country;
}

function diameter(f: Tier2Only<MapFacility>): number {
  const r = f.stats.reports;
  if (r === "<5") return 16;
  return Math.round(18 + Math.sqrt(r) * 4.5);
}

function prefersReducedMotion(): boolean {
  return window.matchMedia("(prefers-reduced-motion: reduce)").matches;
}

export function FacilityMap({ facilities, selectedId, province, country }: Props) {
  const router = useRouter();
  const pathname = usePathname();
  const containerRef = useRef<HTMLDivElement>(null);
  const mapRef = useRef<MapLibreMap | null>(null);
  const [markerEls, setMarkerEls] = useState<Map<string, HTMLElement> | null>(null);
  const [activeId, setActiveId] = useState<string | null>(null);
  const [mapError, setMapError] = useState(false);

  // Only facilities with at least one report in the period are drawn.
  // Bigger circles first, so smaller ones sit on top and stay clickable.
  const visible = facilities
    .filter((f) => f.stats.reports !== 0)
    .sort((a, b) => diameter(b) - diameter(a));

  const select = (id: string | null) => {
    router.replace(`${pathname}?${id ? `facility=${id}` : `country=${country}`}`, { scroll: false });
  };

  // Create the map once.
  useEffect(() => {
    let cancelled = false;
    const markers: Marker[] = [];

    (async () => {
      const maplibre = await import("maplibre-gl");
      if (cancelled || !containerRef.current) return;
      maplibre.setWorkerUrl(WORKER_URL);

      const map = new maplibre.Map({
        container: containerRef.current,
        style: STYLE_URL,
        bounds: COUNTRY_BOUNDS[country],
        fitBoundsOptions: { padding: 24 },
        maxZoom: MAX_ZOOM,
        minZoom: 3.5,
        maxBounds: [
          [-25, -50],
          [55, 65],
        ],
        attributionControl: false,
        dragRotate: false,
        pitchWithRotate: false,
        touchPitch: false,
      });
      map.touchZoomRotate.disableRotation();
      map.keyboard.disableRotation();
      map.addControl(new maplibre.AttributionControl({ compact: true }), "bottom-right");
      // If the base map never loads (offline, tiles blocked), say so. Markers still work.
      let loaded = false;
      map.once("load", () => {
        loaded = true;
      });
      map.on("error", () => {
        if (!loaded) setMapError(true);
      });
      // Markers slide out from under a still cursor when the camera moves, and the
      // browser never fires mouseleave. Close the tooltip so it never goes stale.
      map.on("movestart", () => setActiveId(null));
      mapRef.current = map;

      const els = new Map<string, HTMLElement>();
      // Added biggest first: later markers sit on top, so small circles stay clickable.
      for (const f of visible) {
        const el = document.createElement("div");
        el.className = styles.markerHost ?? "";
        markers.push(new maplibre.Marker({ element: el, anchor: "center" }).setLngLat([f.site.lng, f.site.lat]).addTo(map));
        els.set(f.site.id, el);
      }
      setMarkerEls(els);
    })();

    return () => {
      cancelled = true;
      markers.forEach((m) => m.remove());
      mapRef.current?.remove();
      mapRef.current = null;
    };
    // Facilities are fixed for the page's lifetime, so the map is built once.
  }, []);

  // Move the camera when the selection or province changes.
  useEffect(() => {
    const map = mapRef.current;
    if (!map || !markerEls) return;
    const f = facilities.find((x) => x.site.id === selectedId);
    const animate = !prefersReducedMotion();
    if (f) {
      map.flyTo({ center: [f.site.lng, f.site.lat], zoom: Math.max(map.getZoom(), FACILITY_ZOOM), animate });
      return;
    }
    const here = province ? facilities.filter((x) => x.site.province === province) : [];
    if (here.length > 0) {
      const lngs = here.map((x) => x.site.lng);
      const lats = here.map((x) => x.site.lat);
      map.fitBounds(
        [
          [Math.min(...lngs), Math.min(...lats)],
          [Math.max(...lngs), Math.max(...lats)],
        ],
        { padding: 120, maxZoom: 7.5, animate },
      );
    } else {
      map.fitBounds(COUNTRY_BOUNDS[country], { padding: 24, animate });
    }
  }, [selectedId, province, country, markerEls, facilities]);

  // Keep the hovered or focused marker above its neighbours.
  useEffect(() => {
    if (!markerEls) return;
    markerEls.forEach((el, id) => {
      el.style.zIndex = id === activeId ? "3" : id === selectedId ? "2" : "1";
    });
  }, [activeId, selectedId, markerEls]);

  const zoomBy = (delta: number) => {
    const map = mapRef.current;
    if (!map) return;
    map.easeTo({ zoom: map.getZoom() + delta, animate: !prefersReducedMotion() });
  };

  return (
    <section className={styles.wrap} aria-labelledby="map-heading">
      <div className={styles.head}>
        <h2 id="map-heading" className={styles.heading}>
          Facilities with reported failures
        </h2>
        <p className={styles.hint}>Select a circle to see details. Use Tab to move between facilities.</p>
      </div>

      <div className={styles.frame}>
        <div ref={containerRef} className={styles.map} aria-hidden={mapError ? true : undefined} />

        {mapError && (
          <p className={styles.error} role="status">
            The base map could not load. Facilities are still listed in the panel.
          </p>
        )}

        <div className={styles.zoom} role="group" aria-label="Map zoom">
          <button type="button" className={styles.zoomButton} onClick={() => zoomBy(1)} aria-label="Zoom in">
            <span aria-hidden="true">+</span>
          </button>
          <button type="button" className={styles.zoomButton} onClick={() => zoomBy(-1)} aria-label="Zoom out">
            <span aria-hidden="true">&#8722;</span>
          </button>
        </div>

        {(selectedId || province) && (
          <button type="button" className={styles.reset} onClick={() => select(null)}>
            Show all of {COUNTRY_LABELS[country]}
          </button>
        )}
      </div>

      {markerEls &&
        visible.map((f) => {
          const el = markerEls.get(f.site.id);
          if (!el) return null;
          const d = diameter(f);
          const isSelected = f.site.id === selectedId;
          const isActive = f.site.id === activeId;
          const type = FACILITY_TYPE_LABELS[f.site.type];
          const provinceName = PROVINCE_LABELS[f.site.province];
          const label = `${f.site.name}, ${type.one}, ${provinceName}. ${countText(f.stats.reports)} reports. Failure level: ${LEVEL_TEXT[f.level]}.`;
          return createPortal(
            <>
              <button
                type="button"
                className={styles.marker}
                style={{ width: Math.max(44, d), height: Math.max(44, d) }}
                aria-label={label}
                aria-pressed={isSelected}
                onClick={() => select(f.site.id)}
                onMouseEnter={() => setActiveId(f.site.id)}
                onMouseLeave={() => setActiveId((id) => (id === f.site.id ? null : id))}
                onFocus={() => setActiveId(f.site.id)}
                onBlur={() => setActiveId((id) => (id === f.site.id ? null : id))}
              >
                <span
                  className={styles.dot}
                  data-level={f.level}
                  data-selected={isSelected || undefined}
                  data-dim={(province && f.site.province !== province) || undefined}
                  style={{ width: d, height: d }}
                  aria-hidden="true"
                >
                  {d >= 30 && <Count value={f.stats.reports} />}
                </span>
              </button>
              {isActive && (
                <div className={styles.tooltip} role="tooltip">
                  <strong className={styles.tipName}>{f.site.name}</strong>
                  <span className={styles.tipMeta}>
                    {type.one} · {provinceName}
                  </span>
                  <span>
                    <Count value={f.stats.reports} /> reports
                    {f.topIssue && <> · most common: {FAILURE_LABELS[f.topIssue]}</>}
                  </span>
                  <span>
                    Failure level: <strong>{LEVEL_TEXT[f.level]}</strong>
                    {f.stats.failureIndex !== null && (
                      <> ({f.stats.failureIndex.toFixed(1)} times a typical {type.one.toLowerCase()})</>
                    )}
                  </span>
                  {!isSelected && <span className={styles.tipCta}>Select for details</span>}
                </div>
              )}
            </>,
            el,
            f.site.id,
          );
        })}
    </section>
  );
}
