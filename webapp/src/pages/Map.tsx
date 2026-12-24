import {
  AlertCircle,
  Clock,
  Download,
  RefreshCw,
  ScanLine,
} from "lucide-react";
import { useCallback, useEffect, useState } from "react";
import { API_BASE, api, type DreameMapResponse } from "../lib/api";

export default function MapPage() {
  const [mapData, setMapData] = useState<DreameMapResponse | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [showRaw, setShowRaw] = useState(false);

  const fetchMap = useCallback(async () => {
    setLoading(true);
    try {
      setMapData(await api.getMap());
      setError(null);
    } catch (e) {
      // Keep the last map on screen; its capture time says how old it is.
      setError(e instanceof Error ? e.message : "Failed to load map");
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    // A moving robot uploads a new map for each request, which takes a few
    // seconds, so the next one is timed from the end of the last.
    let stopped = false;
    let timer: number | undefined;
    const poll = async () => {
      await fetchMap();
      if (!stopped) timer = window.setTimeout(poll, 15000);
    };
    poll();
    return () => {
      stopped = true;
      clearTimeout(timer);
    };
  }, [fetchMap]);

  const isTimeout = error?.toLowerCase().includes("timed out") ?? false;

  return (
    <div
      className="flex flex-col py-4 px-4 sm:px-6 max-w-5xl mx-auto"
      data-testid="map-page"
    >
      <div className="flex items-center justify-between mb-6">
        <div className="flex items-center gap-4">
          <ScanLine className="text-amber-400 w-8 h-8" />
          <div>
            <h1
              className="text-2xl font-bold text-white tracking-tight"
              data-testid="map-title"
            >
              LIDAR Map
            </h1>
            <p className="text-slate-400 text-sm">
              Dreame D20 Pro floor map, trail and robot position
            </p>
          </div>
        </div>
        <div className="flex items-center gap-2">
          {mapData && (
            <a
              href={`${API_BASE}/api/v1/map/dxf`}
              download="dreame_map.dxf"
              title="Floor plan in millimeters, for CAD programs"
              data-testid="map-dxf"
              className="flex items-center gap-2 px-4 py-2 rounded-xl border border-white/10 bg-white/5 text-slate-400 hover:text-slate-200 hover:bg-white/10 text-sm"
            >
              <Download size={14} />
              DXF for CAD
            </a>
          )}
          <button
            type="button"
            onClick={fetchMap}
            disabled={loading}
            data-testid="map-refresh"
            className="flex items-center gap-2 px-4 py-2 rounded-xl border border-white/10 bg-white/5 text-slate-400 hover:text-slate-200 hover:bg-white/10 text-sm disabled:opacity-50"
          >
            <RefreshCw size={14} className={loading ? "animate-spin" : ""} />
            Refresh
          </button>
        </div>
      </div>

      {loading && !mapData && !error && (
        <div className="flex justify-center py-24 text-slate-500">
          <RefreshCw className="w-8 h-8 animate-spin mr-2" />
          Loading map…
        </div>
      )}

      {error && (
        <div
          className={`flex items-start gap-3 p-4 mb-6 rounded-2xl border ${
            isTimeout
              ? "border-blue-500/20 bg-blue-500/10 text-blue-200"
              : "border-amber-500/20 bg-amber-500/10 text-amber-200"
          }`}
        >
          {isTimeout ? (
            <Clock className="w-5 h-5 flex-shrink-0 mt-0.5" />
          ) : (
            <AlertCircle className="w-5 h-5 flex-shrink-0 mt-0.5" />
          )}
          <div>
            <p className="font-medium">
              {isTimeout ? "Map request timed out" : "Map unavailable"}
            </p>
            <p className="text-sm opacity-80 mt-1">{error}</p>
          </div>
        </div>
      )}

      {mapData && (
        <div className="flex flex-col gap-6">
          <div className="rounded-2xl border border-white/10 bg-[#0f0f12]/80 overflow-hidden">
            {mapData.image ? (
              <img
                src={`data:image/png;base64,${mapData.image}`}
                alt="Dreame map"
                data-testid="map-image"
                className="w-full h-auto max-h-[70vh] object-contain bg-black/40"
              />
            ) : (
              <p className="p-4 text-amber-200 text-sm">
                The robot sent a map, but it could not be drawn:{" "}
                {mapData.render_error ?? "no reason given"}
              </p>
            )}
            <p
              className="p-2 text-xs text-slate-500 border-t border-white/5"
              data-testid="map-captured-at"
            >
              {mapData.captured_at
                ? `Captured by the robot ${new Date(mapData.captured_at).toLocaleString()}`
                : "Capture time unknown"}
            </p>
          </div>
          <div className="rounded-2xl border border-white/10 bg-[#0f0f12]/80 overflow-hidden">
            <button
              type="button"
              onClick={() => setShowRaw((v) => !v)}
              className="w-full px-4 py-3 flex items-center justify-between text-left text-sm font-medium text-slate-300 hover:bg-white/5"
            >
              <span>Raw response</span>
              <span className="text-slate-500">
                {showRaw ? "Hide" : "Show"}
              </span>
            </button>
            {showRaw && (
              <pre className="p-4 pt-0 text-xs text-slate-400 overflow-auto max-h-64 border-t border-white/5 font-mono whitespace-pre-wrap break-all">
                {JSON.stringify(mapData, null, 2)}
              </pre>
            )}
          </div>
        </div>
      )}
    </div>
  );
}
