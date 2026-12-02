"use client";

import { useEffect, useState } from "react";
import Link from "next/link";
import { useLocale, useTranslations } from "next-intl";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Archive, CalendarDays, CheckCircle2, HeartPulse, LockKeyhole, Pencil, Plus, RotateCcw, UserRound, UsersRound } from "lucide-react";
import { z } from "zod";
import { zodResolver } from "@hookform/resolvers/zod";
import { useForm } from "react-hook-form";
import { Alert, AlertDescription } from "@/components/ui/alert";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card } from "@/components/ui/card";
import { Dialog, DialogContent, DialogDescription, DialogFooter, DialogHeader, DialogTitle } from "@/components/ui/dialog";
import { Input } from "@/components/ui/input";
import { NativeSelect } from "@/components/ui/native-select";
import {
  AlertDialog,
  AlertDialogAction,
  AlertDialogCancel,
  AlertDialogContent,
  AlertDialogDescription,
  AlertDialogFooter,
  AlertDialogHeader,
  AlertDialogTitle,
} from "@/components/ui/alert-dialog";
import { Field } from "@/components/auth/field";
import { ErrorState } from "@/components/common/states";
import { api } from "@/lib/api/endpoints";
import type { FamilyMember, FamilyMemberInput, PregnancyStatus, Sex } from "@/lib/api/types";
import { formatDate } from "@/lib/format";

const RELATIONSHIPS = ["parent", "partner", "child", "sibling", "grandparent", "other"] as const;
const SEXES = ["female", "male", "intersex", "prefer_not_to_say"] as const satisfies readonly Sex[];
const PREGNANCY = ["unknown", "pregnant", "not_pregnant", "not_applicable"] as const satisfies readonly PregnancyStatus[];

type Draft = { kind: "new" } | { kind: "edit"; member: FamilyMember };

function memberInitials(name: string) {
  return name
    .trim()
    .split(/\s+/)
    .slice(0, 2)
    .map((part) => part[0])
    .join("")
    .toLocaleUpperCase();
}

function MemberCard({
  member,
  onEdit,
  onArchive,
  onRestore,
  busy,
}: {
  member: FamilyMember;
  onEdit: (member: FamilyMember) => void;
  onArchive: (member: FamilyMember) => void;
  onRestore: (member: FamilyMember) => void;
  busy: boolean;
}) {
  const t = useTranslations("profile.family");
  const locale = useLocale();

  return (
    <Card className={`group relative overflow-hidden p-4 transition duration-200 hover:-translate-y-0.5 hover:shadow-soft sm:p-5 ${member.is_archived ? "opacity-80" : ""}`}>
      <div className="absolute inset-x-0 top-0 h-1 bg-gradient-to-r from-brand via-primary to-teal-400" aria-hidden />
      <div className="flex items-start gap-3.5">
        <span className="flex size-12 shrink-0 items-center justify-center rounded-2xl bg-primary-soft text-sm font-bold text-primary ring-1 ring-primary/10">
          {memberInitials(member.display_name) || <UserRound className="size-5" aria-hidden />}
        </span>
        <div className="min-w-0 flex-1 pt-0.5">
          <div className="flex flex-wrap items-center gap-2">
            <h3 className="truncate font-semibold tracking-tight">{member.display_name}</h3>
            {member.is_archived ? <Badge variant="muted">{t("archivedBadge")}</Badge> : null}
          </div>
          <p className="mt-1 text-sm text-muted-foreground">{t(`relationships.${member.relationship}`)}</p>
        </div>
        {!member.is_archived ? (
          <Button type="button" variant="ghost" size="icon" className="size-9 shrink-0" onClick={() => onEdit(member)} aria-label={t("editMember")}>
            <Pencil className="size-4" aria-hidden />
          </Button>
        ) : null}
      </div>

      <div className="mt-4 grid gap-2 border-t border-border/80 pt-3 text-sm text-muted-foreground">
        {member.date_of_birth ? (
          <p className="flex items-center gap-2">
            <CalendarDays className="size-4 shrink-0 text-primary/75" aria-hidden />
            <span>{formatDate(member.date_of_birth, locale)}</span>
          </p>
        ) : null}
        {member.known_conditions.length ? (
          <p className="flex items-center gap-2">
            <HeartPulse className="size-4 shrink-0 text-primary/75" aria-hidden />
            <span className="truncate">{member.known_conditions.slice(0, 2).join(", ")}{member.known_conditions.length > 2 ? ` +${member.known_conditions.length - 2}` : ""}</span>
          </p>
        ) : null}
        {!member.date_of_birth && !member.known_conditions.length ? <p className="min-h-5">&nbsp;</p> : null}
      </div>

      <div className="mt-4 flex flex-wrap items-center gap-2 border-t border-border/80 pt-3">
        <Button asChild size="sm" className="flex-1 sm:flex-none">
          <Link href={`/reports?member=${encodeURIComponent(member.id)}`}>{t("viewReports")}</Link>
        </Button>
        {member.is_archived ? (
          <Button type="button" variant="outline" size="sm" className="flex-1 sm:flex-none" disabled={busy} onClick={() => onRestore(member)}>
            <RotateCcw aria-hidden />
            {t("restoreMember")}
          </Button>
        ) : (
          <Button type="button" variant="ghost" size="sm" className="flex-1 sm:flex-none" disabled={busy} onClick={() => onArchive(member)}>
            <Archive aria-hidden />
            {t("archiveMember")}
          </Button>
        )}
      </div>
    </Card>
  );
}

export function FamilyMembersSection() {
  const t = useTranslations("profile");
  const tf = useTranslations("profile.family");
  const tc = useTranslations("common");
  const queryClient = useQueryClient();
  const [draft, setDraft] = useState<Draft | null>(null);
  const [archiveCandidate, setArchiveCandidate] = useState<FamilyMember | null>(null);
  const [notice, setNotice] = useState("");

  const membersQuery = useQuery({
    queryKey: ["familyMembers", true],
    queryFn: () => api.familyMembers(true),
  });

  const schema = z.object({
    display_name: z.string().trim().min(1).max(120),
    relationship: z.enum(RELATIONSHIPS),
    date_of_birth: z.string().refine((value) => !value || (/^\d{4}-\d{2}-\d{2}$/.test(value) && new Date(`${value}T00:00:00`) <= new Date() && Number(value.slice(0, 4)) >= 1900), t("invalidDob")),
    sex: z.enum(["", ...SEXES]),
    pregnancy_status: z.enum(PREGNANCY),
    known_conditions: z.string().max(1200),
  });
  type Values = z.infer<typeof schema>;

  const { register, handleSubmit, reset, formState: { errors } } = useForm<Values>({
    resolver: zodResolver(schema),
    defaultValues: { display_name: "", relationship: "other", date_of_birth: "", sex: "", pregnancy_status: "unknown", known_conditions: "" },
  });

  useEffect(() => {
    if (!draft) return;
    const member = draft.kind === "edit" ? draft.member : null;
    reset({
      display_name: member?.display_name ?? "",
      relationship: member?.relationship ?? "other",
      date_of_birth: member?.date_of_birth ?? "",
      sex: member?.sex ?? "",
      pregnancy_status: member?.pregnancy_status ?? "unknown",
      known_conditions: member?.known_conditions.join(", ") ?? "",
    });
  }, [draft, reset]);

  const save = useMutation({
    mutationFn: (payload: FamilyMemberInput) =>
      draft?.kind === "edit" ? api.updateFamilyMember(draft.member.id, payload) : api.createFamilyMember(payload),
    onSuccess: async () => {
      setDraft(null);
      setNotice(tf("savedMember"));
      await queryClient.invalidateQueries({ queryKey: ["familyMembers"] });
    },
  });
  const archive = useMutation({
    mutationFn: (member: FamilyMember) => api.archiveFamilyMember(member.id),
    onSuccess: async () => {
      setArchiveCandidate(null);
      await queryClient.invalidateQueries({ queryKey: ["familyMembers"] });
    },
  });
  const restore = useMutation({
    mutationFn: (member: FamilyMember) => api.restoreFamilyMember(member.id),
    onSuccess: async () => {
      setNotice(tf("restoreSuccess"));
      await queryClient.invalidateQueries({ queryKey: ["familyMembers"] });
    },
  });

  const members = membersQuery.data ?? [];
  const activeMembers = members.filter((member) => !member.is_archived);
  const archivedMembers = members.filter((member) => member.is_archived);
  const maxMembers = activeMembers.length >= 10;

  function submit(values: Values) {
    setNotice("");
    save.mutate({
      display_name: values.display_name,
      relationship: values.relationship,
      date_of_birth: values.date_of_birth || null,
      sex: (values.sex || null) as Sex | null,
      pregnancy_status: values.pregnancy_status,
      known_conditions: values.known_conditions.split(",").map((condition) => condition.trim()).filter(Boolean).slice(0, 20),
    });
  }

  return (
    <section aria-labelledby="family-members-title" className="space-y-4">
      <div className="overflow-hidden rounded-[1.75rem] border border-primary/15 bg-gradient-to-br from-primary-soft/70 via-card to-teal-50/70 shadow-soft dark:to-card">
        <div className="flex flex-col gap-5 p-5 sm:p-7 lg:flex-row lg:items-center lg:justify-between">
          <div className="flex items-start gap-4">
            <span className="flex size-12 shrink-0 items-center justify-center rounded-2xl bg-card text-primary shadow-soft ring-1 ring-primary/10">
              <UsersRound className="size-6" aria-hidden />
            </span>
            <div className="min-w-0">
              <div className="flex flex-wrap items-center gap-2">
                <h2 id="family-members-title" className="text-xl font-semibold tracking-tight">{tf("title")}</h2>
                <Badge variant="info">{tf("memberCount", { count: activeMembers.length })}</Badge>
              </div>
              <p className="mt-1 max-w-2xl text-sm leading-relaxed text-muted-foreground">{tf("subtitle")}</p>
              <p className="mt-3 flex items-center gap-1.5 text-xs font-medium text-primary/90">
                <LockKeyhole className="size-3.5" aria-hidden />
                {tf("privateNote")}
              </p>
            </div>
          </div>
          <Button type="button" className="w-full shrink-0 sm:w-auto" disabled={maxMembers} onClick={() => { setNotice(""); setDraft({ kind: "new" }); }}>
            <Plus aria-hidden />
            {tf("addMember")}
          </Button>
        </div>
        {maxMembers ? <p className="border-t border-primary/10 bg-card/70 px-5 py-3 text-sm text-muted-foreground sm:px-7">{tf("limitReached")}</p> : null}
      </div>

      {notice ? (
        <p role="status" className="flex items-center gap-2 text-sm font-medium text-success-strong">
          <CheckCircle2 className="size-4" aria-hidden />
          {notice}
        </p>
      ) : null}
      {restore.isError ? <Alert variant="destructive" role="alert"><AlertDescription>{restore.error instanceof Error ? restore.error.message : t("saveError")}</AlertDescription></Alert> : null}
      {membersQuery.isLoading ? (
        <div className="grid gap-3 sm:grid-cols-2"><Card className="h-44 animate-pulse bg-muted/60" /><Card className="h-44 animate-pulse bg-muted/60" /></div>
      ) : membersQuery.isError ? (
        <ErrorState error={membersQuery.error} onRetry={() => void membersQuery.refetch()} />
      ) : activeMembers.length ? (
        <ul className="grid gap-3 sm:grid-cols-2" aria-busy={archive.isPending || restore.isPending}>
          {activeMembers.map((member) => (
            <li key={member.id}>
              <MemberCard member={member} onEdit={(value) => { setNotice(""); setDraft({ kind: "edit", member: value }); }} onArchive={setArchiveCandidate} onRestore={(value) => restore.mutate(value)} busy={archive.isPending || restore.isPending} />
            </li>
          ))}
        </ul>
      ) : (
        <Card className="border-dashed bg-card/70 px-5 py-8 text-center sm:px-8 sm:py-10">
          <span className="mx-auto flex size-12 items-center justify-center rounded-2xl bg-primary-soft text-primary"><UserRound className="size-6" aria-hidden /></span>
          <h3 className="mt-3 font-semibold">{tf("memberCount", { count: 0 })}</h3>
          <p className="mx-auto mt-1 max-w-md text-sm text-muted-foreground">{tf("formDescription")}</p>
          <Button type="button" className="mt-4" onClick={() => setDraft({ kind: "new" })}>
            <Plus aria-hidden />
            {tf("addFirst")}
          </Button>
        </Card>
      )}

      {archivedMembers.length ? (
        <details className="group rounded-2xl border border-border bg-card p-4 sm:p-5">
          <summary className="cursor-pointer list-none font-semibold marker:hidden [&::-webkit-details-marker]:hidden">
            <span className="inline-flex items-center gap-2"><Archive className="size-4 text-muted-foreground" aria-hidden />{tf("archivedSection")}<Badge variant="muted">{archivedMembers.length}</Badge></span>
            <span className="ml-2 text-xs font-normal text-muted-foreground">{tf("archiveNote")}</span>
          </summary>
          <ul className="mt-4 grid gap-3 sm:grid-cols-2">
            {archivedMembers.map((member) => (
              <li key={member.id}>
                <MemberCard member={member} onEdit={() => undefined} onArchive={() => undefined} onRestore={(value) => restore.mutate(value)} busy={restore.isPending} />
              </li>
            ))}
          </ul>
        </details>
      ) : null}

      <Dialog open={draft !== null} onOpenChange={(open) => { if (!open) { setDraft(null); save.reset(); } }}>
        <DialogContent className="max-w-2xl gap-0 overflow-hidden p-0">
          <div className="bg-gradient-to-r from-primary-soft/80 to-teal-50/80 px-5 py-5 sm:px-7 dark:to-muted">
            <DialogHeader>
              <DialogTitle>{draft?.kind === "edit" ? tf("editTitle") : tf("addTitle")}</DialogTitle>
              <DialogDescription>{tf("formDescription")}</DialogDescription>
            </DialogHeader>
          </div>
          <form onSubmit={handleSubmit(submit)} noValidate className="space-y-5 p-5 sm:p-7">
            <div className="grid gap-4 sm:grid-cols-2">
              <Field id="family-name" label={tf("name")} error={errors.display_name?.message}>
                <Input id="family-name" autoComplete="off" aria-invalid={Boolean(errors.display_name)} {...register("display_name")} />
              </Field>
              <Field id="family-relationship" label={tf("relationship")} error={errors.relationship?.message}>
                <NativeSelect id="family-relationship" {...register("relationship")}>
                  {RELATIONSHIPS.map((relationship) => <option key={relationship} value={relationship}>{tf(`relationships.${relationship}`)}</option>)}
                </NativeSelect>
              </Field>
              <Field id="family-dob" label={tf("dateOfBirth")} optionalLabel={tc("optional")} error={errors.date_of_birth?.message}>
                <Input id="family-dob" type="date" max={new Date().toISOString().slice(0, 10)} aria-invalid={Boolean(errors.date_of_birth)} {...register("date_of_birth")} />
              </Field>
              <Field id="family-sex" label={tf("sex")} optionalLabel={tc("optional")}>
                <NativeSelect id="family-sex" {...register("sex")}>
                  <option value="">{t("sexOptions.unset")}</option>
                  {SEXES.map((sex) => <option key={sex} value={sex}>{t(`sexOptions.${sex}`)}</option>)}
                </NativeSelect>
              </Field>
              <Field id="family-pregnancy" label={tf("pregnancy")}>
                <NativeSelect id="family-pregnancy" {...register("pregnancy_status")}>
                  {PREGNANCY.map((status) => <option key={status} value={status}>{t(`pregnancyOptions.${status}`)}</option>)}
                </NativeSelect>
              </Field>
              <div className="sm:col-span-2">
                <Field id="family-conditions" label={tf("conditions")} hint={tf("conditionsHelp")} optionalLabel={tc("optional")} error={errors.known_conditions?.message}>
                  <Input id="family-conditions" aria-describedby="family-conditions-hint" {...register("known_conditions")} />
                </Field>
              </div>
            </div>
            {save.isError ? <Alert variant="destructive" role="alert"><AlertDescription>{save.error instanceof Error ? save.error.message : t("saveError")}</AlertDescription></Alert> : null}
            <DialogFooter className="border-t border-border pt-4">
              <Button type="button" variant="outline" disabled={save.isPending} onClick={() => setDraft(null)}>{tc("cancel")}</Button>
              <Button type="submit" disabled={save.isPending}>{save.isPending ? tc("saving") : tf("saveMember")}</Button>
            </DialogFooter>
          </form>
        </DialogContent>
      </Dialog>

      <AlertDialog open={archiveCandidate !== null} onOpenChange={(open) => { if (!open) setArchiveCandidate(null); }}>
        <AlertDialogContent>
          <AlertDialogHeader>
            <AlertDialogTitle>{tf("archiveTitle", { name: archiveCandidate?.display_name ?? "" })}</AlertDialogTitle>
            <AlertDialogDescription>{tf("archiveBody")}</AlertDialogDescription>
          </AlertDialogHeader>
          {archive.isError ? <p role="alert" className="text-sm text-emergency-strong">{archive.error instanceof Error ? archive.error.message : t("saveError")}</p> : null}
          <AlertDialogFooter>
            <AlertDialogCancel disabled={archive.isPending}>{tc("cancel")}</AlertDialogCancel>
            <AlertDialogAction disabled={archive.isPending} onClick={(event) => { event.preventDefault(); if (archiveCandidate) archive.mutate(archiveCandidate); }}>{tf("archiveConfirm")}</AlertDialogAction>
          </AlertDialogFooter>
        </AlertDialogContent>
      </AlertDialog>
    </section>
  );
}
