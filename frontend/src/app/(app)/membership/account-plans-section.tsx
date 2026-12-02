"use client";

import { useState, type FormEvent } from "react";
import Link from "next/link";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import {
  Activity,
  ArrowRight,
  BadgeCheck,
  CalendarClock,
  CalendarDays,
  Check,
  ClipboardList,
  Clock3,
  HeartPulse,
  Leaf,
  MapPin,
  Moon,
  ShieldCheck,
  Sparkles,
  Stethoscope,
  UserRound,
  UsersRound,
  X,
} from "lucide-react";
import { useLocale, useTranslations } from "next-intl";
import { Alert, AlertDescription, AlertTitle } from "@/components/ui/alert";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card } from "@/components/ui/card";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { NativeSelect } from "@/components/ui/native-select";
import { Textarea } from "@/components/ui/textarea";
import { api } from "@/lib/api/endpoints";
import type { MembershipTier } from "@/lib/api/types";

const PLANS = [
  { key: "free", icon: ShieldCheck, features: ["free.reports", "free.analysis", "free.family", "free.careSearch", "free.guidance"] },
  { key: "premium", icon: Stethoscope, features: ["premium.freeIncluded", "premium.providers", "premium.video", "premium.inPerson", "premium.reportShare"] },
  { key: "personal", icon: HeartPulse, features: ["personal.premiumIncluded", "personal.assignedTeam", "personal.reportReviews", "personal.checkIns", "personal.carePlan"] },
] as const;

function todayLocal() {
  const now = new Date();
  return `${now.getFullYear()}-${String(now.getMonth() + 1).padStart(2, "0")}-${String(now.getDate()).padStart(2, "0")}`;
}

function formatDate(value: string | null, locale: string) {
  if (!value) return "";
  return new Intl.DateTimeFormat(locale, { dateStyle: "medium", timeStyle: value.includes("T") ? "short" : undefined }).format(new Date(value));
}

function FormError({ error, fallback }: { error: unknown; fallback: string }) {
  if (!error) return null;
  const message = error instanceof Error ? error.message : fallback;
  return <p role="alert" className="text-sm font-medium text-emergency-strong">{message}</p>;
}

export function AccountPlansSection() {
  const t = useTranslations("profile.plans");
  const tc = useTranslations("common");
  const locale = useLocale();
  const queryClient = useQueryClient();
  const [appointmentType, setAppointmentType] = useState<"physician" | "dietitian">("physician");
  const [visitMode, setVisitMode] = useState<"video" | "in_person">("video");
  const [preferredTime, setPreferredTime] = useState("");
  const [familyMemberId, setFamilyMemberId] = useState("");
  const [appointmentNote, setAppointmentNote] = useState("");
  const [logDate, setLogDate] = useState(() => new Date().toISOString().slice(0, 10));
  const [steps, setSteps] = useState("");
  const [sleepHours, setSleepHours] = useState("");
  const [waterMl, setWaterMl] = useState("");
  const [mood, setMood] = useState("");
  const [wellnessNote, setWellnessNote] = useState("");

  const membership = useQuery({ queryKey: ["membership"], queryFn: api.membership });
  const family = useQuery({ queryKey: ["familyMembers"], queryFn: () => api.familyMembers() });
  const requests = useQuery({ queryKey: ["careRequests"], queryFn: api.careRequests });
  const plans = useQuery({ queryKey: ["carePlans"], queryFn: api.carePlans });
  const wellness = useQuery({ queryKey: ["wellnessLogs"], queryFn: () => api.wellnessLogs(null) });
  const tier: MembershipTier = membership.data?.tier ?? "free";
  const personalRequestPending = requests.data?.some((request) => request.request_type === "personal_care" && request.status === "requested");
  const activePlan = plans.data?.find((plan) => plan.family_member_id === null);

  const selectTier = useMutation({
    mutationFn: api.updateMembership,
    onSuccess: async () => {
      await queryClient.invalidateQueries({ queryKey: ["membership"] });
    },
  });
  const appointment = useMutation({
    mutationFn: api.createCareRequest,
    onSuccess: async () => {
      setPreferredTime("");
      setAppointmentNote("");
      await queryClient.invalidateQueries({ queryKey: ["careRequests"] });
    },
  });
  const personalCareRequest = useMutation({
    mutationFn: () => api.createCareRequest({ request_type: "personal_care" }),
    onSuccess: async () => {
      await queryClient.invalidateQueries({ queryKey: ["careRequests"] });
    },
  });
  const cancelRequest = useMutation({
    mutationFn: api.cancelCareRequest,
    onSuccess: async () => {
      await queryClient.invalidateQueries({ queryKey: ["careRequests"] });
    },
  });
  const savePlan = useMutation({
    mutationFn: api.saveCarePlan,
    onSuccess: async () => {
      await queryClient.invalidateQueries({ queryKey: ["carePlans"] });
    },
  });
  const saveLog = useMutation({
    mutationFn: api.saveWellnessLog,
    onSuccess: async () => {
      await queryClient.invalidateQueries({ queryKey: ["wellnessLogs"] });
    },
  });

  function submitAppointment(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (!preferredTime) return;
    appointment.mutate({
      request_type: "consultation",
      provider_type: appointmentType,
      visit_mode: visitMode,
      preferred_at: new Date(preferredTime).toISOString(),
      family_member_id: familyMemberId || null,
      note: appointmentNote.trim() || null,
    });
  }

  function submitPlan(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const formData = new FormData(event.currentTarget);
    const calorieValue = String(formData.get("daily_calorie_target") ?? "");
    savePlan.mutate({
      title: String(formData.get("title") ?? "").trim(),
      focus: String(formData.get("focus") ?? "").trim(),
      daily_calorie_target: calorieValue ? Number(calorieValue) : null,
      note: String(formData.get("note") ?? "").trim() || null,
    });
  }

  function submitWellness(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    saveLog.mutate({
      log_date: logDate || todayLocal(),
      steps: steps ? Number(steps) : null,
      sleep_minutes: sleepHours ? Math.round(Number(sleepHours) * 60) : null,
      water_ml: waterMl ? Number(waterMl) : null,
      mood: mood ? Number(mood) : null,
      note: wellnessNote.trim() || null,
    });
  }

  const requestsList = requests.data ?? [];
  const wellnessRows = wellness.data ?? [];
  const familyMembers = family.data ?? [];

  return (
    <section aria-labelledby="account-plans-title" className="space-y-6 sm:space-y-8">
      <div className="overflow-hidden rounded-[1.75rem] border border-primary/15 bg-gradient-to-br from-primary-soft/80 via-card to-teal-50/70 shadow-soft dark:to-card">
        <div className="flex flex-col gap-5 p-5 sm:p-7 lg:flex-row lg:items-end lg:justify-between">
          <div className="max-w-2xl space-y-2">
            <p className="flex items-center gap-2 text-xs font-semibold uppercase tracking-[0.16em] text-primary">
              <Sparkles className="size-4" aria-hidden />{t("eyebrow")}
            </p>
            <h1 id="account-plans-title" className="text-2xl font-semibold tracking-tight sm:text-3xl">{t("title")}</h1>
            <p className="text-sm leading-relaxed text-muted-foreground sm:text-[15px]">{t("subtitle")}</p>
          </div>
          <div className="flex flex-wrap items-center gap-2">
            <Badge variant="info">{t("workspace.previewPill")}</Badge>
            <Badge variant="success">{t("activePlan", { plan: t(`${tier}.title`) })}</Badge>
          </div>
        </div>
        <div className="border-t border-primary/10 bg-card/55 px-5 py-3.5 text-sm leading-relaxed text-muted-foreground sm:px-7">
          {t("workspace.previewNote")}
        </div>
      </div>

      {membership.isError ? (
        <Alert variant="destructive"><X aria-hidden /><AlertTitle>{tc("genericError")}</AlertTitle><AlertDescription>{t("workspace.loadError")}</AlertDescription></Alert>
      ) : null}

      <div className="grid gap-4 lg:grid-cols-3">
        {PLANS.map((plan) => {
          const Icon = plan.icon;
          const selected = tier === plan.key;
          const isPersonal = plan.key === "personal";
          return (
            <Card
              key={plan.key}
              className={`relative flex h-full flex-col overflow-hidden p-5 transition-shadow hover:shadow-soft sm:p-6 ${
                selected ? "border-primary/40 ring-2 ring-primary/10" : isPersonal ? "border-primary/20 bg-gradient-to-br from-primary-soft/50 via-card to-cyan-50/50 dark:to-card" : ""
              }`}
            >
              {isPersonal ? <div className="absolute inset-x-0 top-0 h-1 bg-gradient-to-r from-primary via-cyan-500 to-teal-400" aria-hidden /> : null}
              <div className="flex items-start justify-between gap-3">
                <span className={`flex size-11 shrink-0 items-center justify-center rounded-2xl ${isPersonal ? "bg-card text-primary shadow-soft" : "bg-primary-soft text-primary"}`}>
                  <Icon className="size-5" aria-hidden />
                </span>
                {selected ? <Badge variant="success"><Check aria-hidden />{t("workspace.selected")}</Badge> : null}
              </div>
              <div className="mt-5">
                <h2 className="text-lg font-semibold tracking-tight">{t(`${plan.key}.title`)}</h2>
                <p className="mt-1 min-h-10 text-sm leading-relaxed text-muted-foreground">{t(`${plan.key}.summary`)}</p>
              </div>
              <ul className="mt-5 flex-1 space-y-3 border-t border-border/80 pt-4">
                {plan.features.map((feature) => (
                  <li key={feature} className="flex items-start gap-2.5 text-sm leading-snug">
                    <span className="mt-0.5 flex size-5 shrink-0 items-center justify-center rounded-full bg-success-soft text-success-strong"><BadgeCheck className="size-3.5" aria-hidden /></span>
                    <span>{t(feature)}</span>
                  </li>
                ))}
              </ul>
              <Button
                type="button"
                variant={selected ? "outline" : isPersonal ? "default" : "secondary"}
                disabled={selected || selectTier.isPending}
                className="mt-6 w-full"
                onClick={() => selectTier.mutate(plan.key as MembershipTier)}
              >
                {selected ? t("workspace.selected") : t("workspace.previewTier", { plan: t(`${plan.key}.title`) })}
                {!selected ? <ArrowRight aria-hidden /> : null}
              </Button>
              {selectTier.isError ? <p role="alert" className="mt-2 text-xs text-emergency-strong">{selectTier.error.message}</p> : null}
            </Card>
          );
        })}
      </div>

      {tier === "free" ? (
        <Card className="flex flex-col gap-4 border-primary/10 p-5 sm:flex-row sm:items-center sm:justify-between sm:p-6">
          <div className="flex items-start gap-3">
            <span className="flex size-10 shrink-0 items-center justify-center rounded-xl bg-primary-soft text-primary"><ClipboardList className="size-5" aria-hidden /></span>
            <div><h2 className="font-semibold">{t("workspace.freeTitle")}</h2><p className="mt-1 max-w-2xl text-sm leading-relaxed text-muted-foreground">{t("workspace.freeBody")}</p></div>
          </div>
          <div className="flex flex-wrap gap-2 sm:shrink-0">
            <Button asChild variant="outline" size="sm"><Link href="/reports">{t("workspace.openReports")}<ArrowRight aria-hidden /></Link></Button>
            <Button asChild variant="outline" size="sm"><Link href="/find-care"><MapPin aria-hidden />{t("workspace.findCare")}</Link></Button>
          </div>
        </Card>
      ) : (
        <>
          <div className="grid gap-5 xl:grid-cols-[1.1fr_0.9fr]">
            <Card className="p-5 sm:p-6">
              <div className="mb-5 flex items-start gap-3">
                <span className="flex size-11 shrink-0 items-center justify-center rounded-2xl bg-primary-soft text-primary"><CalendarClock className="size-5" aria-hidden /></span>
                <div><h2 className="text-lg font-semibold tracking-tight">{t("workspace.requestTitle")}</h2><p className="mt-1 text-sm leading-relaxed text-muted-foreground">{t("workspace.requestBody")}</p></div>
              </div>
              <Alert variant="info" className="mb-5"><Clock3 aria-hidden /><AlertTitle>{t("workspace.pendingTitle")}</AlertTitle><AlertDescription>{t("workspace.pendingBody")}</AlertDescription></Alert>
              <form onSubmit={submitAppointment} className="grid gap-4 sm:grid-cols-2">
                <div className="space-y-2">
                  <Label htmlFor="appointment-provider">{t("workspace.clinicianType")}</Label>
                  <NativeSelect id="appointment-provider" value={appointmentType} onChange={(event) => setAppointmentType(event.target.value as "physician" | "dietitian")}>
                    <option value="physician">{t("workspace.physician")}</option>
                    <option value="dietitian">{t("workspace.dietitian")}</option>
                  </NativeSelect>
                </div>
                <div className="space-y-2">
                  <Label htmlFor="appointment-mode">{t("workspace.visitFormat")}</Label>
                  <NativeSelect id="appointment-mode" value={visitMode} onChange={(event) => setVisitMode(event.target.value as "video" | "in_person")}>
                    <option value="video">{t("workspace.video")}</option>
                    <option value="in_person">{t("workspace.inPerson")}</option>
                  </NativeSelect>
                </div>
                <div className="space-y-2">
                  <Label htmlFor="appointment-time">{t("workspace.preferredTime")}</Label>
                  <Input id="appointment-time" type="datetime-local" value={preferredTime} onChange={(event) => setPreferredTime(event.target.value)} required />
                </div>
                <div className="space-y-2">
                  <Label htmlFor="appointment-member">{t("workspace.whoFor")}</Label>
                  <NativeSelect id="appointment-member" value={familyMemberId} onChange={(event) => setFamilyMemberId(event.target.value)}>
                    <option value="">{t("workspace.accountHolder")}</option>
                    {familyMembers.map((member) => <option key={member.id} value={member.id}>{member.display_name}</option>)}
                  </NativeSelect>
                </div>
                <div className="space-y-2 sm:col-span-2">
                  <Label htmlFor="appointment-note">{t("workspace.visitNote")}</Label>
                  <Textarea id="appointment-note" value={appointmentNote} onChange={(event) => setAppointmentNote(event.target.value)} maxLength={1000} rows={3} placeholder={t("workspace.visitNoteHint")} />
                </div>
                <div className="flex flex-col gap-3 sm:col-span-2 sm:flex-row sm:items-center sm:justify-between">
                  <FormError error={appointment.error} fallback={t("workspace.saveError")} />
                  <div className="flex flex-col gap-2 sm:flex-row">
                    <Button asChild type="button" variant="outline" className="w-full sm:w-auto"><Link href="/reports"><ClipboardList aria-hidden />{t("workspace.openReports")}</Link></Button>
                    <Button type="submit" disabled={appointment.isPending || !preferredTime} className="w-full sm:w-auto">
                      <CalendarDays aria-hidden />{appointment.isPending ? tc("saving") : t("workspace.submitRequest")}
                    </Button>
                  </div>
                </div>
                {appointment.isSuccess ? <p role="status" className="sm:col-span-2 text-sm font-medium text-success-strong">{t("workspace.requestSaved")}</p> : null}
              </form>
            </Card>

            <Card className="p-5 sm:p-6">
              <div className="flex items-start gap-3">
                <span className="flex size-11 shrink-0 items-center justify-center rounded-2xl bg-primary-soft text-primary"><UserRound className="size-5" aria-hidden /></span>
                <div><h2 className="text-lg font-semibold tracking-tight">{t("workspace.requestsTitle")}</h2><p className="mt-1 text-sm leading-relaxed text-muted-foreground">{t("workspace.requestsBody")}</p></div>
              </div>
              {requests.isLoading ? <p className="mt-6 text-sm text-muted-foreground">{tc("loading")}</p> : requestsList.length ? (
                <ul className="mt-5 space-y-3">
                  {requestsList.map((request) => (
                    <li key={request.id} className="rounded-2xl border border-border bg-muted/35 p-4">
                      <div className="flex flex-wrap items-start justify-between gap-3">
                        <div className="min-w-0">
                          <p className="font-semibold">{request.request_type === "personal_care" ? t("workspace.personalIntake") : request.provider_type === "dietitian" ? t("workspace.dietitian") : t("workspace.physician")}</p>
                          <p className="mt-1 text-sm text-muted-foreground">{request.request_type === "consultation" ? `${request.visit_mode === "video" ? t("workspace.video") : t("workspace.inPerson")} · ${formatDate(request.preferred_at, locale)}` : t("workspace.intakeRequest")}</p>
                          {request.family_member_name ? <p className="mt-1 text-xs text-muted-foreground">{t("workspace.forPerson", { name: request.family_member_name })}</p> : null}
                        </div>
                        <Badge variant={request.status === "requested" ? "warning" : "muted"}>{request.status === "requested" ? t("workspace.requested") : t("workspace.cancelled")}</Badge>
                      </div>
                      {request.note ? <p className="mt-3 border-t border-border pt-3 text-sm leading-relaxed">{request.note}</p> : null}
                      {request.status === "requested" ? <Button type="button" size="sm" variant="ghost" className="mt-2 text-muted-foreground" disabled={cancelRequest.isPending} onClick={() => cancelRequest.mutate(request.id)}><X aria-hidden />{t("workspace.cancelRequest")}</Button> : null}
                    </li>
                  ))}
                </ul>
              ) : <p className="mt-5 rounded-xl border border-dashed border-border px-4 py-6 text-center text-sm text-muted-foreground">{t("workspace.noRequests")}</p>}
              <FormError error={cancelRequest.error} fallback={t("workspace.saveError")} />
            </Card>
          </div>

          {tier === "personal" ? (
            <div className="grid gap-5 xl:grid-cols-2">
              <Card className="overflow-hidden border-primary/15">
                <div className="bg-gradient-to-r from-primary-soft/70 to-teal-50/60 p-5 dark:to-card sm:p-6">
                  <div className="flex items-start gap-3">
                    <span className="flex size-11 shrink-0 items-center justify-center rounded-2xl bg-card text-primary shadow-soft"><UsersRound className="size-5" aria-hidden /></span>
                    <div className="min-w-0 flex-1"><h2 className="text-lg font-semibold tracking-tight">{t("workspace.teamTitle")}</h2><p className="mt-1 text-sm leading-relaxed text-muted-foreground">{t("workspace.teamBody")}</p></div>
                    <Badge variant={personalRequestPending ? "warning" : "muted"}>{personalRequestPending ? t("workspace.pending") : t("workspace.notAssigned")}</Badge>
                  </div>
                </div>
                <div className="flex flex-col gap-3 p-5 sm:flex-row sm:items-center sm:justify-between sm:p-6">
                  <p className="max-w-lg text-sm leading-relaxed text-muted-foreground">{t("workspace.teamNotice")}</p>
                  <Button type="button" variant="secondary" disabled={Boolean(personalRequestPending) || personalCareRequest.isPending} onClick={() => personalCareRequest.mutate()} className="w-full sm:w-auto">
                    <UsersRound aria-hidden />{personalRequestPending ? t("workspace.requested") : t("workspace.requestTeam")}
                  </Button>
                </div>
                <div className="px-5 pb-5 sm:px-6"><FormError error={personalCareRequest.error} fallback={t("workspace.saveError")} />{personalCareRequest.isSuccess ? <p role="status" className="text-sm font-medium text-success-strong">{t("workspace.teamRequestSaved")}</p> : null}</div>
              </Card>

              <Card className="p-5 sm:p-6">
                <div className="mb-5 flex items-start gap-3">
                  <span className="flex size-11 shrink-0 items-center justify-center rounded-2xl bg-success-soft text-success-strong"><Leaf className="size-5" aria-hidden /></span>
                  <div><h2 className="text-lg font-semibold tracking-tight">{t("workspace.planTitle")}</h2><p className="mt-1 text-sm leading-relaxed text-muted-foreground">{t("workspace.planBody")}</p></div>
                </div>
                <form key={activePlan?.updated_at ?? "new-plan"} onSubmit={submitPlan} className="grid gap-4 sm:grid-cols-2">
                  <div className="space-y-2 sm:col-span-2"><Label htmlFor="plan-name">{t("workspace.planName")}</Label><Input id="plan-name" name="title" defaultValue={activePlan?.title ?? ""} maxLength={100} required placeholder={t("workspace.planNameHint")} /></div>
                  <div className="space-y-2"><Label htmlFor="plan-focus">{t("workspace.planFocus")}</Label><Input id="plan-focus" name="focus" defaultValue={activePlan?.focus ?? ""} maxLength={300} required placeholder={t("workspace.planFocusHint")} /></div>
                  <div className="space-y-2"><Label htmlFor="calorie-target">{t("workspace.calorieTarget")}</Label><Input id="calorie-target" name="daily_calorie_target" type="number" min={800} max={6000} step={50} defaultValue={activePlan?.daily_calorie_target?.toString() ?? ""} placeholder={t("workspace.optional")} /></div>
                  <div className="space-y-2 sm:col-span-2"><Label htmlFor="plan-note">{t("workspace.planNotes")}</Label><Textarea id="plan-note" name="note" defaultValue={activePlan?.note ?? ""} maxLength={2000} rows={3} placeholder={t("workspace.planNotesHint")} /></div>
                  <Alert variant="info" className="sm:col-span-2"><ClipboardList aria-hidden /><AlertDescription>{t("workspace.planSafety")}</AlertDescription></Alert>
                  <div className="flex flex-col gap-3 sm:col-span-2 sm:flex-row sm:items-center sm:justify-between"><FormError error={savePlan.error} fallback={t("workspace.saveError")} /><Button type="submit" disabled={savePlan.isPending} className="w-full sm:w-auto"><Check aria-hidden />{savePlan.isPending ? tc("saving") : t("workspace.savePlan")}</Button></div>
                  {savePlan.isSuccess ? <p role="status" className="sm:col-span-2 text-sm font-medium text-success-strong">{t("workspace.planSaved")}</p> : null}
                </form>
              </Card>
            </div>
          ) : null}
        </>
      )}

      <div className="grid gap-5 xl:grid-cols-[0.9fr_1.1fr]">
        <Card className="p-5 sm:p-6">
          <div className="mb-5 flex items-start gap-3">
            <span className="flex size-11 shrink-0 items-center justify-center rounded-2xl bg-info-soft text-info"><Activity className="size-5" aria-hidden /></span>
            <div><h2 className="text-lg font-semibold tracking-tight">{t("workspace.wellnessTitle")}</h2><p className="mt-1 text-sm leading-relaxed text-muted-foreground">{t("workspace.wellnessBody")}</p></div>
          </div>
          <form onSubmit={submitWellness} className="grid gap-4 sm:grid-cols-2">
            <div className="space-y-2 sm:col-span-2"><Label htmlFor="wellness-date">{t("workspace.logDate")}</Label><Input id="wellness-date" type="date" max={todayLocal()} value={logDate} onChange={(event) => setLogDate(event.target.value)} required /></div>
            <div className="space-y-2"><Label htmlFor="wellness-steps">{t("workspace.steps")}</Label><Input id="wellness-steps" type="number" min={0} max={100000} value={steps} onChange={(event) => setSteps(event.target.value)} placeholder={t("workspace.optional")} /></div>
            <div className="space-y-2"><Label htmlFor="wellness-sleep">{t("workspace.sleep")}</Label><div className="relative"><Input id="wellness-sleep" type="number" min={0} max={24} step={0.25} value={sleepHours} onChange={(event) => setSleepHours(event.target.value)} placeholder={t("workspace.optional")} className="pr-12" /><span className="pointer-events-none absolute right-3 top-1/2 -translate-y-1/2 text-xs text-muted-foreground">{t("workspace.hours")}</span></div></div>
            <div className="space-y-2"><Label htmlFor="wellness-water">{t("workspace.water")}</Label><div className="relative"><Input id="wellness-water" type="number" min={0} max={10000} step={100} value={waterMl} onChange={(event) => setWaterMl(event.target.value)} placeholder={t("workspace.optional")} className="pr-12" /><span className="pointer-events-none absolute right-3 top-1/2 -translate-y-1/2 text-xs text-muted-foreground">ml</span></div></div>
            <div className="space-y-2"><Label htmlFor="wellness-mood">{t("workspace.mood")}</Label><NativeSelect id="wellness-mood" value={mood} onChange={(event) => setMood(event.target.value)}><option value="">{t("workspace.optional")}</option>{[1, 2, 3, 4, 5].map((value) => <option key={value} value={value}>{value} / 5</option>)}</NativeSelect></div>
            <div className="space-y-2 sm:col-span-2"><Label htmlFor="wellness-note">{t("workspace.dailyNote")}</Label><Textarea id="wellness-note" value={wellnessNote} onChange={(event) => setWellnessNote(event.target.value)} maxLength={500} rows={2} placeholder={t("workspace.dailyNoteHint")} /></div>
            <div className="flex flex-col gap-3 sm:col-span-2 sm:flex-row sm:items-center sm:justify-between"><FormError error={saveLog.error} fallback={t("workspace.saveError")} /><Button type="submit" disabled={saveLog.isPending || !logDate} className="w-full sm:w-auto"><Activity aria-hidden />{saveLog.isPending ? tc("saving") : t("workspace.saveLog")}</Button></div>
            {saveLog.isSuccess ? <p role="status" className="sm:col-span-2 text-sm font-medium text-success-strong">{t("workspace.logSaved")}</p> : null}
          </form>
          <p className="mt-4 flex items-start gap-2 border-t border-border pt-4 text-xs leading-relaxed text-muted-foreground"><Moon className="mt-0.5 size-4 shrink-0" aria-hidden />{t("workspace.manualOnly")}</p>
        </Card>

        <Card className="p-5 sm:p-6">
          <div className="flex items-start justify-between gap-3">
            <div className="flex items-start gap-3"><span className="flex size-11 shrink-0 items-center justify-center rounded-2xl bg-primary-soft text-primary"><Activity className="size-5" aria-hidden /></span><div><h2 className="text-lg font-semibold tracking-tight">{t("workspace.historyTitle")}</h2><p className="mt-1 text-sm leading-relaxed text-muted-foreground">{t("workspace.historyBody")}</p></div></div>
            <Badge variant="muted">{wellnessRows.length}</Badge>
          </div>
          {wellness.isLoading ? <p className="mt-6 text-sm text-muted-foreground">{tc("loading")}</p> : wellnessRows.length ? (
            <ul className="mt-5 divide-y divide-border">
              {wellnessRows.slice(0, 8).map((entry) => (
                <li key={entry.id} className="flex flex-col gap-2 py-4 first:pt-0 sm:flex-row sm:items-center sm:justify-between">
                  <div><p className="font-medium">{formatDate(entry.log_date, locale)}</p>{entry.note ? <p className="mt-1 max-w-md text-sm text-muted-foreground">{entry.note}</p> : null}</div>
                  <div className="flex flex-wrap gap-2">
                    {entry.steps !== null ? <Badge variant="outline"><Activity aria-hidden />{entry.steps.toLocaleString()} {t("workspace.stepUnit")}</Badge> : null}
                    {entry.sleep_minutes !== null ? <Badge variant="outline"><Moon aria-hidden />{(entry.sleep_minutes / 60).toFixed(1)} {t("workspace.hours")}</Badge> : null}
                    {entry.water_ml !== null ? <Badge variant="outline">{entry.water_ml} ml</Badge> : null}
                    {entry.mood !== null ? <Badge variant="outline">{t("workspace.moodShort", { score: entry.mood })}</Badge> : null}
                  </div>
                </li>
              ))}
            </ul>
          ) : <div className="mt-5 rounded-2xl border border-dashed border-border px-4 py-10 text-center"><Activity className="mx-auto size-7 text-muted-foreground/70" aria-hidden /><p className="mt-3 text-sm font-medium">{t("workspace.noLogs")}</p><p className="mt-1 text-xs text-muted-foreground">{t("workspace.noLogsHint")}</p></div>}
        </Card>
      </div>

      <Alert variant="warning"><ShieldCheck aria-hidden /><AlertTitle>{t("workspace.serviceLimitsTitle")}</AlertTitle><AlertDescription>{t("workspace.serviceLimitsBody")}</AlertDescription></Alert>
    </section>
  );
}
