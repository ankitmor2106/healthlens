"use client";

import { useId, useRef, useState } from "react";
import Link from "next/link";
import { useSearchParams } from "next/navigation";
import { useTranslations } from "next-intl";
import { useMutation } from "@tanstack/react-query";
import {
  AlertTriangle,
  Building2,
  Clock,
  ExternalLink,
  FileText,
  LocateFixed,
  MapPin,
  Navigation,
  Phone,
  Search,
  ServerOff,
  Siren,
  Star,
} from "lucide-react";
import { PageHeader } from "@/components/common/page-header";
import { ErrorState } from "@/components/common/states";
import { FieldMessage } from "@/components/common/form-error";
import { Alert, AlertDescription, AlertTitle } from "@/components/ui/alert";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card } from "@/components/ui/card";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { RadioGroup, RadioGroupItem } from "@/components/ui/radio-group";
import { api } from "@/lib/api/endpoints";
import { isApiError } from "@/lib/api/client";
import type { CareSearchRequest, CareSearchResponse, CareType, Facility } from "@/lib/api/types";
import { GeoError, getCurrentPosition, googleMapsSearchUrl, type GeoErrorKind } from "@/lib/geolocation";
import { usePublicConfig } from "@/lib/hooks/use-public-config";
import { cn } from "@/lib/utils";

const CARE_TYPES: CareType[] = ["emergency", "urgent_care", "routine"];
const EMBED_KEY = process.env.NEXT_PUBLIC_GOOGLE_MAPS_EMBED_KEY;

function parseType(v: string | null): CareType {
  return CARE_TYPES.includes(v as CareType) ? (v as CareType) : "urgent_care";
}

function FacilityCard({ f }: { f: Facility }) {
  const t = useTranslations("care");
  const tc = useTranslations("common");
  const categoryKey = (["hospital", "doctor", "clinic"] as const).find((c) => c === f.category) ?? "other";
  const statusKey = (["OPERATIONAL", "CLOSED_TEMPORARILY", "CLOSED_PERMANENTLY"] as const).find((s) => s === f.operational_status) ?? "unknown";
  return (
    <li className="rounded-2xl border border-border bg-card p-4 shadow-soft sm:p-5" data-testid="facility-card">
      <div className="flex items-start gap-3">
        <span className="flex size-10 shrink-0 items-center justify-center rounded-xl bg-primary-soft text-primary">
          <Building2 className="size-5" aria-hidden />
        </span>
        <div className="min-w-0 flex-1">
          <h3 className="font-semibold leading-snug">{f.name}</h3>
          <p className="text-sm text-muted-foreground">{t(`category.${categoryKey}`)}</p>
          {f.address ? <p className="mt-1 text-sm">{f.address}</p> : null}
        </div>
      </div>

      <div className="mt-3 flex flex-wrap gap-2">
        {f.distance_km != null ? (
          <Badge variant="outline">
            <MapPin aria-hidden />
            {t("distance", { distance: f.distance_km.toFixed(1) })}
          </Badge>
        ) : null}
        {f.travel_time_minutes != null ? (
          <Badge variant="outline">
            <Navigation aria-hidden />
            {t("travel", { minutes: Math.round(f.travel_time_minutes) })}
          </Badge>
        ) : null}
        {f.open_now === true ? (
          <Badge variant="success">
            <Clock aria-hidden />
            {t("openNow")}
          </Badge>
        ) : f.open_now === false ? (
          <Badge variant="muted">
            <Clock aria-hidden />
            {t("closedNow")}
          </Badge>
        ) : (
          <Badge variant="muted">
            <Clock aria-hidden />
            {t("hoursUnknown")}
          </Badge>
        )}
        {statusKey !== "OPERATIONAL" ? <Badge variant="warning">{t(`status.${statusKey}`)}</Badge> : null}
        {f.emergency_hint ? (
          <Badge variant="info">
            <Siren aria-hidden />
            {t("emergencyHint")}
          </Badge>
        ) : null}
      </div>

      <p className="mt-3 flex items-start gap-2 rounded-lg bg-warning-soft px-3 py-2 text-sm font-medium text-warning-strong">
        <AlertTriangle className="mt-0.5 size-4 shrink-0" aria-hidden />
        {t("edUnverified")}
      </p>

      {f.opening_hours?.length ? (
        <details className="mt-3 text-sm">
          <summary className="inline-flex min-h-11 cursor-pointer items-center font-medium text-primary">{t("hours")}</summary>
          <ul className="mt-1 space-y-0.5 pl-1 text-muted-foreground">
            {f.opening_hours.map((h, i) => (
              <li key={i}>{h}</li>
            ))}
          </ul>
        </details>
      ) : null}

      <div className="mt-3 flex flex-wrap gap-2">
        {f.phone ? (
          <Button asChild size="sm">
            <a href={`tel:${f.phone.replace(/[^\d+]/g, "")}`} aria-label={t("call", { name: f.name })}>
              <Phone aria-hidden />
              {f.phone}
            </a>
          </Button>
        ) : null}
        {f.directions_url ? (
          <Button asChild size="sm" variant="outline">
            <a href={f.directions_url} target="_blank" rel="noopener noreferrer" aria-label={`${t("directionsTo", { name: f.name })} ${tc("opensInNewTab")}`}>
              <Navigation aria-hidden />
              {t("directions")}
            </a>
          </Button>
        ) : null}
        {f.maps_url ? (
          <Button asChild size="sm" variant="ghost">
            <a href={f.maps_url} target="_blank" rel="noopener noreferrer">
              <ExternalLink aria-hidden />
              {t("mapsLink")}
              <span className="sr-only"> {tc("opensInNewTab")}</span>
            </a>
          </Button>
        ) : null}
      </div>

      {f.rating != null ? (
        <p className="mt-2 flex items-center gap-1 text-xs text-muted-foreground">
          <Star className="size-3.5" aria-hidden />
          {t("rating", { rating: f.rating.toFixed(1), count: f.rating_count ?? 0 })}
        </p>
      ) : null}
    </li>
  );
}

export function FindCareView() {
  const t = useTranslations("care");
  const tc = useTranslations("common");
  const params = useSearchParams();
  const reportId = params.get("report");
  const ids = useId();
  const manualRef = useRef<HTMLInputElement>(null);
  const { data: config } = usePublicConfig();
  const emergencyNumber = config?.emergency_number ?? "112";
  // true / false once the public config has loaded; undefined while loading (or if it failed).
  const searchAvailable = config?.facility_search_configured;

  const [careType, setCareType] = useState<CareType>(parseType(params.get("type")));
  const [placeText, setPlaceText] = useState("");
  const [submittedPlace, setSubmittedPlace] = useState("");
  const [manualError, setManualError] = useState<string | null>(null);
  const [geoError, setGeoError] = useState<GeoErrorKind | null>(null);
  const [locating, setLocating] = useState(false);
  const [lastCoords, setLastCoords] = useState<{ lat: number; lng: number } | null>(null);
  const [notConfigured, setNotConfigured] = useState(false);

  const search = useMutation<CareSearchResponse, unknown, CareSearchRequest>({
    mutationFn: (body) => api.searchCare(body),
    onError: (e) => {
      if (isApiError(e) && e.code === "facility_search_not_configured") setNotConfigured(true);
    },
  });

  async function searchNearMe() {
    setGeoError(null);
    setManualError(null);
    setLocating(true);
    try {
      const pos = await getCurrentPosition();
      setLocating(false);
      // Coordinates are rounded (~100 m) before leaving the browser and never stored.
      const lat = Math.round(pos.latitude * 1000) / 1000;
      const lng = Math.round(pos.longitude * 1000) / 1000;
      setLastCoords({ lat, lng });
      setSubmittedPlace("");
      search.mutate({ care_type: careType, latitude: lat, longitude: lng, location_consent: true });
    } catch (e) {
      setLocating(false);
      setGeoError(e instanceof GeoError ? e.kind : "unavailable");
      requestAnimationFrame(() => manualRef.current?.focus());
    }
  }

  function submitManual(e: React.FormEvent) {
    e.preventDefault();
    const text = placeText.trim();
    if (!text) {
      setManualError(t("manualRequired"));
      return;
    }
    setManualError(null);
    setSubmittedPlace(text);
    setLastCoords(null);
    if (searchAvailable === false) {
      setNotConfigured(true);
      return;
    }
    search.mutate({ care_type: careType, query_text: text.slice(0, 80) });
  }

  const showNotConfigured = notConfigured || searchAvailable === false;
  const mapsQueryPlace = submittedPlace || placeText.trim();
  const mapsUrl = mapsQueryPlace ? googleMapsSearchUrl(mapsQueryPlace, (place) => t("mapsQuery", { place })) : null;
  const results = search.data;
  const otherError = search.isError && !(isApiError(search.error) && search.error.code === "facility_search_not_configured");
  const embedQuery = submittedPlace
    ? `q=${encodeURIComponent(t("mapsQuery", { place: submittedPlace }))}`
    : lastCoords
      ? `q=hospital&center=${lastCoords.lat},${lastCoords.lng}&zoom=13`
      : null;

  return (
    <div className="mx-auto max-w-3xl space-y-6">
      <PageHeader
        title={t("title")}
        description={t("subtitle")}
        eyebrow={
          reportId ? (
            <Link href={`/reports/${reportId}`} className="inline-flex items-center gap-1.5 hover:underline">
              <FileText className="size-4" aria-hidden />
              {t("fromReport")}
            </Link>
          ) : undefined
        }
      />

      {careType === "emergency" ? (
        <section role="alert" className="rounded-2xl border-2 border-[#991b1b] bg-[#b91c1c] p-5 text-white shadow-card" data-testid="care-emergency-banner">
          <div className="flex items-start gap-3">
            <Siren className="mt-0.5 size-6 shrink-0" aria-hidden />
            <div>
              <h2 className="text-lg font-bold">{t("emergencyBannerTitle", { number: emergencyNumber })}</h2>
              <p className="mt-1 text-[15px]">{t("emergencyBannerBody")}</p>
            </div>
          </div>
          <Button asChild variant="emergency" size="xl" className="mt-4 w-full text-lg font-bold sm:w-auto">
            <a href={`tel:${emergencyNumber}`}>
              <Phone className="size-5" aria-hidden />
              {tc("callEmergency", { number: emergencyNumber })}
            </a>
          </Button>
        </section>
      ) : null}

      <Card className="p-5 sm:p-6">
        <fieldset>
          <legend className="text-base font-semibold">{t("typeLegend")}</legend>
          <RadioGroup value={careType} onValueChange={(v) => setCareType(v as CareType)} className="mt-3 gap-2 sm:grid-cols-3">
            {CARE_TYPES.map((ct) => (
              <div
                key={ct}
                className="flex min-h-11 items-start gap-3 rounded-xl border border-border px-3.5 py-3 has-[button[data-state=checked]]:border-brand has-[button[data-state=checked]]:bg-primary-soft"
              >
                <RadioGroupItem value={ct} id={`${ids}-${ct}`} className="mt-0.5" data-testid={`care-type-${ct}`} />
                <Label htmlFor={`${ids}-${ct}`} className="cursor-pointer">
                  <span className="block">{t(`types.${ct}`)}</span>
                  <span className="mt-0.5 block text-xs font-normal text-muted-foreground">{t(`typeHelp.${ct}`)}</span>
                </Label>
              </div>
            ))}
          </RadioGroup>
        </fieldset>
      </Card>

      {showNotConfigured ? (
        <Alert variant="warning" role="status" data-testid="care-not-configured">
          <ServerOff aria-hidden />
          <AlertTitle>{t("notConfiguredTitle")}</AlertTitle>
          <AlertDescription className="text-foreground/85">
            <p>{t("notConfiguredBody")}</p>
            <div className="mt-3 flex flex-col gap-2 sm:flex-row">
              <Button asChild variant="destructive" size="sm">
                <a href={`tel:${emergencyNumber}`}>
                  <Phone aria-hidden />
                  {tc("callEmergency", { number: emergencyNumber })}
                </a>
              </Button>
              {mapsUrl ? (
                <Button asChild variant="outline" size="sm">
                  <a href={mapsUrl} target="_blank" rel="noopener noreferrer" data-testid="google-maps-link">
                    <ExternalLink aria-hidden />
                    {t("searchGoogleMaps")}
                    <span className="sr-only"> {tc("opensInNewTab")}</span>
                  </a>
                </Button>
              ) : (
                <p className="text-sm text-muted-foreground">{t("mapsNeedsPlace")}</p>
              )}
            </div>
          </AlertDescription>
        </Alert>
      ) : null}

      {searchAvailable === true ? (
        <Card className="p-5 sm:p-6" data-testid="location-card">
          <h2 className="flex items-center gap-2 text-base font-semibold">
            <LocateFixed className="size-5 text-primary" aria-hidden />
            {t("locationTitle")}
          </h2>
          <p className="mt-2 text-sm leading-relaxed text-muted-foreground" id={`${ids}-why`}>
            {t("locationWhy")}
          </p>
          <Button className="mt-4" onClick={() => void searchNearMe()} disabled={locating || search.isPending} aria-describedby={`${ids}-why`} data-testid="use-location">
            <LocateFixed aria-hidden />
            {locating ? t("locating") : t("locationButton")}
          </Button>
          <p className="mt-2 text-xs text-muted-foreground">{t("consentNote")}</p>
          {geoError ? (
            <Alert variant="warning" className="mt-4" role="alert" data-testid="geo-error" data-kind={geoError}>
              <AlertTriangle aria-hidden />
              <AlertDescription className="text-foreground">
                {geoError === "denied"
                  ? t("locationDenied")
                  : geoError === "timeout"
                    ? t("locationTimeout")
                    : geoError === "unsupported"
                      ? t("locationUnsupported")
                      : t("locationUnavailable")}
              </AlertDescription>
            </Alert>
          ) : null}
        </Card>
      ) : null}

      <Card className="p-5 sm:p-6">
        <h2 className="flex items-center gap-2 text-base font-semibold">
          <Search className="size-5 text-primary" aria-hidden />
          {searchAvailable === true ? t("manualTitle") : t("manualLabel")}
        </h2>
        <form onSubmit={submitManual} noValidate className="mt-3 flex flex-col gap-3 sm:flex-row sm:items-start">
          <div className="flex-1 space-y-1.5">
            <Label htmlFor={`${ids}-place`} className="sr-only">
              {t("manualLabel")}
            </Label>
            <Input
              ref={manualRef}
              id={`${ids}-place`}
              value={placeText}
              onChange={(e) => setPlaceText(e.target.value)}
              placeholder={t("manualPlaceholder")}
              maxLength={80}
              autoComplete="address-level2"
              aria-invalid={Boolean(manualError)}
              aria-describedby={manualError ? `${ids}-place-error` : undefined}
              data-testid="manual-location"
            />
            <FieldMessage id={`${ids}-place-error`}>{manualError}</FieldMessage>
          </div>
          <Button type="submit" variant="outline" disabled={search.isPending} data-testid="manual-search">
            <Search aria-hidden />
            {search.isPending ? t("searching") : t("manualSubmit")}
          </Button>
        </form>
      </Card>

      {otherError ? <ErrorState error={search.error} /> : null}

      {results ? (
        <section aria-labelledby={`${ids}-results`} className="space-y-4" data-testid="care-results">
          <div className="flex items-baseline justify-between gap-3">
            <h2 id={`${ids}-results`} className="text-lg font-semibold">
              {t("resultsTitle")}
            </h2>
            <p className="text-sm text-muted-foreground" aria-live="polite">
              {t("resultsCount", { count: results.facilities.length })}
            </p>
          </div>
          {results.facilities.length === 0 ? (
            <Card className="space-y-3 p-5">
              <p className="text-sm">{t("noResults")}</p>
              {mapsUrl ? (
                <Button asChild variant="outline" size="sm">
                  <a href={mapsUrl} target="_blank" rel="noopener noreferrer">
                    <ExternalLink aria-hidden />
                    {t("searchGoogleMaps")}
                  </a>
                </Button>
              ) : null}
            </Card>
          ) : (
            <ul className="space-y-3">
              {results.facilities.map((f) => (
                <FacilityCard key={f.id} f={f} />
              ))}
            </ul>
          )}
          {EMBED_KEY && embedQuery ? (
            <iframe
              title={t("mapTitle")}
              className={cn("h-72 w-full rounded-2xl border border-border")}
              loading="lazy"
              referrerPolicy="no-referrer-when-downgrade"
              src={`https://www.google.com/maps/embed/v1/search?key=${encodeURIComponent(EMBED_KEY)}&${embedQuery}`}
            />
          ) : null}
          {results.limitations?.length ? (
            <div className="rounded-xl border border-border bg-muted/40 p-4">
              <h3 className="text-sm font-semibold">{t("limitationsTitle")}</h3>
              <ul className="mt-2 list-disc space-y-1 pl-5 text-sm text-muted-foreground">
                {results.limitations.map((l, i) => (
                  <li key={i}>{l}</li>
                ))}
              </ul>
            </div>
          ) : null}
        </section>
      ) : null}
    </div>
  );
}
