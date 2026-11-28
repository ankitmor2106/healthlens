export type GeoErrorKind = "denied" | "timeout" | "unavailable" | "unsupported";

export interface GeoResult {
  latitude: number;
  longitude: number;
}

export const GEO_TIMEOUT_MS = 10_000;

/** Wraps navigator.geolocation with a 10 s timeout and typed failure reasons. */
export function getCurrentPosition(timeoutMs = GEO_TIMEOUT_MS): Promise<GeoResult> {
  return new Promise((resolve, reject) => {
    if (typeof navigator === "undefined" || !("geolocation" in navigator) || !navigator.geolocation) {
      reject(new GeoError("unsupported"));
      return;
    }
    navigator.geolocation.getCurrentPosition(
      (pos) => resolve({ latitude: pos.coords.latitude, longitude: pos.coords.longitude }),
      (err) => {
        const kind: GeoErrorKind = err.code === 1 ? "denied" : err.code === 3 ? "timeout" : "unavailable";
        reject(new GeoError(kind));
      },
      { enableHighAccuracy: false, timeout: timeoutMs, maximumAge: 5 * 60_000 },
    );
  });
}

export class GeoError extends Error {
  readonly kind: GeoErrorKind;
  constructor(kind: GeoErrorKind) {
    super(kind);
    this.kind = kind;
  }
}

/** Google Maps search URL built ONLY from what the user typed. */
export function googleMapsSearchUrl(placeText: string, queryTemplate: (place: string) => string): string {
  const q = queryTemplate(placeText.trim());
  return `https://www.google.com/maps/search/?api=1&query=${encodeURIComponent(q)}`;
}
