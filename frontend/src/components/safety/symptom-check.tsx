"use client";

import { useId, useState } from "react";
import { useTranslations } from "next-intl";
import { useMutation } from "@tanstack/react-query";
import { CheckCircle2, ClipboardList, Phone } from "lucide-react";
import { Button } from "@/components/ui/button";
import { Card } from "@/components/ui/card";
import { Checkbox } from "@/components/ui/checkbox";
import { Label } from "@/components/ui/label";
import { ErrorState } from "@/components/common/states";
import { api } from "@/lib/api/endpoints";
import type { ContextUpdateResponse } from "@/lib/api/types";
import { EMERGENCY_SYMPTOMS, type EmergencySymptom } from "@/lib/symptoms";
import { urgencyMeta } from "@/lib/urgency";

interface Props {
  reportId: string;
  /** True when the backend says the symptom check has already been completed. */
  completed: boolean;
  emergencyNumber?: string;
  onUpdated: (result: ContextUpdateResponse) => void;
}

/**
 * Brief, accessible emergency symptom check. Posts to /reports/{id}/context and the caller
 * updates the urgency immediately from the deterministic `safety` in the response.
 */
export function SymptomCheck({ reportId, completed, emergencyNumber = "112", onUpdated }: Props) {
  const t = useTranslations("symptoms");
  const tu = useTranslations("urgency");
  const baseId = useId();
  const [selected, setSelected] = useState<Set<EmergencySymptom>>(new Set());
  const [editing, setEditing] = useState(!completed);
  const [validation, setValidation] = useState<string | null>(null);
  const [announcement, setAnnouncement] = useState("");

  const mutation = useMutation({
    mutationFn: (symptoms: EmergencySymptom[]) => api.updateContext(reportId, symptoms),
    onSuccess: (result) => {
      const meta = urgencyMeta(result.safety.urgency);
      setAnnouncement(meta ? t("updated", { label: tu(`labels.${meta.labelKey}`) }) : "");
      setEditing(false);
      onUpdated(result);
    },
  });

  function toggle(code: EmergencySymptom, checked: boolean) {
    setValidation(null);
    setSelected((prev) => {
      const next = new Set(prev);
      if (checked) next.add(code);
      else next.delete(code);
      return next;
    });
  }

  function submitSelected() {
    if (selected.size === 0) {
      setValidation(t("selectOne"));
      return;
    }
    mutation.mutate(EMERGENCY_SYMPTOMS.filter((s) => selected.has(s)));
  }

  function submitNone() {
    setSelected(new Set());
    setValidation(null);
    mutation.mutate([]);
  }

  const live = (
    <p className="sr-only" aria-live="assertive" data-testid="symptom-announcement">
      {announcement}
    </p>
  );

  if (!editing) {
    return (
      <Card className="flex flex-col gap-3 p-5 sm:flex-row sm:items-center sm:justify-between" data-testid="symptom-check-done">
        {live}
        <div className="flex items-start gap-3">
          <CheckCircle2 className="mt-0.5 size-5 shrink-0 text-success-strong" aria-hidden />
          <div>
            <p className="font-semibold">{t("completedTitle")}</p>
            <p className="text-sm text-muted-foreground">{t("completedBody")}</p>
          </div>
        </div>
        <Button variant="outline" size="sm" onClick={() => setEditing(true)}>
          {t("redo")}
        </Button>
      </Card>
    );
  }

  const legendId = `${baseId}-legend`;
  const errorId = `${baseId}-error`;

  return (
    <Card className="p-5 sm:p-6" data-testid="symptom-check">
      {live}
      <div className="flex items-start gap-3">
        <span className="flex size-10 shrink-0 items-center justify-center rounded-full bg-primary-soft text-primary">
          <ClipboardList className="size-5" aria-hidden />
        </span>
        <div className="min-w-0">
          <h2 className="text-lg font-semibold">{t("title")}</h2>
          <p className="mt-1 text-sm text-muted-foreground">{t("description")}</p>
        </div>
      </div>

      <fieldset className="mt-5" aria-describedby={validation ? errorId : undefined}>
        <legend id={legendId} className="sr-only">
          {t("legend")}
        </legend>
        <ul className="grid gap-2 sm:grid-cols-2">
          {EMERGENCY_SYMPTOMS.map((code) => {
            const id = `${baseId}-${code}`;
            return (
              <li key={code}>
                <div className="flex min-h-12 items-start gap-3 rounded-xl border border-border bg-background px-3.5 py-3 has-[button[data-state=checked]]:border-emergency/50 has-[button[data-state=checked]]:bg-emergency-soft">
                  <Checkbox
                    id={id}
                    checked={selected.has(code)}
                    onCheckedChange={(v) => toggle(code, v === true)}
                    disabled={mutation.isPending}
                    className="mt-0.5"
                    data-testid={`symptom-${code}`}
                  />
                  <Label htmlFor={id} className="cursor-pointer text-[15px] font-normal leading-snug">
                    {t(`items.${code}`)}
                  </Label>
                </div>
              </li>
            );
          })}
        </ul>
      </fieldset>

      {validation ? (
        <p id={errorId} role="alert" className="mt-3 text-sm font-medium text-emergency-strong">
          {validation}
        </p>
      ) : null}

      {selected.size > 0 ? (
        <p className="mt-4 flex items-start gap-2 rounded-xl border border-emergency/40 bg-emergency-soft p-3 text-sm font-medium text-emergency-strong">
          <Phone className="mt-0.5 size-4 shrink-0" aria-hidden />
          <span>
            {t("emergencyNote")}{" "}
            <a href={`tel:${emergencyNumber}`} className="font-bold underline underline-offset-2">
              {emergencyNumber}
            </a>
          </span>
        </p>
      ) : null}

      <div className="mt-5 flex flex-col gap-2 sm:flex-row">
        <Button onClick={submitSelected} disabled={mutation.isPending} data-testid="symptom-submit">
          {mutation.isPending ? t("submitting") : t("submit")}
        </Button>
        <Button variant="outline" onClick={submitNone} disabled={mutation.isPending} data-testid="symptom-none">
          {t("none")}
        </Button>
      </div>

      {mutation.isError ? <ErrorState className="mt-4" error={mutation.error} /> : null}
    </Card>
  );
}
