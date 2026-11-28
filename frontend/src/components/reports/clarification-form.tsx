"use client";

import { useId, useState } from "react";
import { useTranslations } from "next-intl";
import { useMutation } from "@tanstack/react-query";
import { AlertTriangle, FileSearch } from "lucide-react";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card } from "@/components/ui/card";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { RadioGroup, RadioGroupItem } from "@/components/ui/radio-group";
import { ErrorState } from "@/components/common/states";
import { FieldMessage } from "@/components/common/form-error";
import { api } from "@/lib/api/endpoints";
import type { ClarificationItem, ClarifyAction, Job } from "@/lib/api/types";

export const CLARIFY_VALUE_PATTERN = /^[<>]?\s*\d+(?:[.,]\d+)?$/;

type Choice = { action: ClarifyAction["action"] | ""; value: string };

interface Props {
  job: Job;
  onSubmitted: (job: Job) => void;
  onViewOriginal?: () => void;
}

/** Lets the user confirm, correct or exclude values the system could not verify. */
export function ClarificationForm({ job, onSubmitted, onViewOriginal }: Props) {
  const t = useTranslations("clarification");
  const baseId = useId();
  const actionable = job.clarification_items.filter((i): i is ClarificationItem & { result_id: string } => Boolean(i.result_id));
  const informational = job.clarification_items.filter((i) => !i.result_id);
  const [choices, setChoices] = useState<Record<string, Choice>>(() =>
    Object.fromEntries(actionable.map((i) => [i.id, { action: "", value: i.candidate_value ?? "" }])),
  );
  const [errors, setErrors] = useState<Record<string, string>>({});
  const [formError, setFormError] = useState<string | null>(null);

  const mutation = useMutation({
    mutationFn: ({ items, skip }: { items: ClarifyAction[]; skip: boolean }) => api.clarifyJob(job.id, items, skip),
    onSuccess: (updated) => onSubmitted(updated),
  });

  function setChoice(id: string, patch: Partial<Choice>) {
    setChoices((prev) => ({ ...prev, [id]: { ...prev[id], ...patch } }));
    setErrors((prev) => {
      const next = { ...prev };
      delete next[id];
      return next;
    });
    setFormError(null);
  }

  function collect(requireAll: boolean): ClarifyAction[] | null {
    const nextErrors: Record<string, string> = {};
    const items: ClarifyAction[] = [];
    for (const item of actionable) {
      const c = choices[item.id];
      if (!c?.action) {
        if (requireAll) nextErrors[item.id] = t("chooseAction");
        continue;
      }
      if (c.action === "correct") {
        const v = c.value.trim();
        if (!CLARIFY_VALUE_PATTERN.test(v)) {
          nextErrors[item.id] = t("correctInvalid");
          continue;
        }
        items.push({ result_id: item.result_id, action: "correct", value: v });
      } else {
        items.push({ result_id: item.result_id, action: c.action });
      }
    }
    setErrors(nextErrors);
    if (Object.keys(nextErrors).length) {
      setFormError(t("chooseAction"));
      return null;
    }
    return items;
  }

  function submit(e: React.FormEvent) {
    e.preventDefault();
    const items = collect(true);
    if (items) mutation.mutate({ items, skip: false });
  }

  function skip() {
    const items = collect(false);
    if (items) mutation.mutate({ items, skip: true });
  }

  return (
    <Card className="p-5 sm:p-6" data-testid="clarification-form">
      <div className="flex items-start gap-3">
        <span className="flex size-10 shrink-0 items-center justify-center rounded-full bg-warning-soft text-warning-strong">
          <FileSearch className="size-5" aria-hidden />
        </span>
        <div>
          <h2 className="text-lg font-semibold">{t("title")}</h2>
          <p className="mt-1 text-sm text-muted-foreground">{t("body")}</p>
          {onViewOriginal ? (
            <Button variant="link" className="mt-1 min-h-11" onClick={onViewOriginal}>
              {t("viewOriginal")}
            </Button>
          ) : null}
        </div>
      </div>

      <form onSubmit={submit} noValidate className="mt-5 space-y-4">
        {actionable.map((item) => {
          const c = choices[item.id];
          const name = item.test_name || t("unnamed");
          const legendId = `${baseId}-${item.id}-legend`;
          const errId = `${baseId}-${item.id}-err`;
          const valueId = `${baseId}-${item.id}-value`;
          return (
            <fieldset
              key={item.id}
              className="rounded-xl border border-border bg-background p-4"
              aria-describedby={errors[item.id] ? errId : undefined}
              data-testid="clarification-item"
            >
              <legend id={legendId} className="sr-only">
                {t("actionLegend", { test: name })}
              </legend>
              <div className="flex flex-wrap items-center gap-2">
                <h3 className="font-semibold">{name}</h3>
                {item.safety_relevant ? (
                  <Badge variant="urgent">
                    <AlertTriangle aria-hidden />
                    {t("safetyRelevant")}
                  </Badge>
                ) : null}
                {item.page_number ? <span className="text-xs text-muted-foreground">{t("page", { page: item.page_number })}</span> : null}
              </div>
              <dl className="mt-2 grid gap-x-6 gap-y-1 text-sm sm:grid-cols-2">
                {item.read_value ? (
                  <div className="flex gap-2">
                    <dt className="text-muted-foreground">{t("readAs")}:</dt>
                    <dd className="font-semibold tabular-nums">
                      {item.read_value} {item.unit ?? ""}
                    </dd>
                  </div>
                ) : null}
                {item.candidate_value && item.candidate_value !== item.read_value ? (
                  <div className="flex gap-2">
                    <dt className="text-muted-foreground">{t("candidate")}:</dt>
                    <dd className="font-semibold tabular-nums">
                      {item.candidate_value} {item.unit ?? ""}
                    </dd>
                  </div>
                ) : null}
              </dl>
              <p className="mt-2 text-sm text-muted-foreground">{item.reason}</p>

              <RadioGroup
                className="mt-3 gap-2"
                value={c?.action ?? ""}
                onValueChange={(v) => setChoice(item.id, { action: v as Choice["action"] })}
                aria-labelledby={legendId}
              >
                {(["confirm", "correct", "exclude"] as const).map((action) => {
                  const id = `${baseId}-${item.id}-${action}`;
                  return (
                    <div key={action} className="flex min-h-11 items-center gap-3">
                      <RadioGroupItem value={action} id={id} data-testid={`clarify-${action}`} />
                      <Label htmlFor={id} className="cursor-pointer font-normal">
                        {t(action)}
                      </Label>
                    </div>
                  );
                })}
              </RadioGroup>
              {c?.action === "correct" ? (
                <div className="mt-2 max-w-xs space-y-1.5 pl-8">
                  <Label htmlFor={valueId}>{t("correctLabel")}</Label>
                  <Input
                    id={valueId}
                    inputMode="decimal"
                    autoComplete="off"
                    value={c.value}
                    onChange={(e) => setChoice(item.id, { value: e.target.value })}
                    aria-invalid={Boolean(errors[item.id])}
                    aria-describedby={`${valueId}-hint${errors[item.id] ? ` ${errId}` : ""}`}
                  />
                  <p id={`${valueId}-hint`} className="text-xs text-muted-foreground">
                    {t("correctHint")}
                  </p>
                </div>
              ) : null}
              <FieldMessage id={errId} className="mt-2">
                {errors[item.id]}
              </FieldMessage>
            </fieldset>
          );
        })}

        {informational.map((item) => (
          <p key={item.id} className="rounded-xl border border-border bg-muted/50 p-3 text-sm text-muted-foreground">
            {item.reason}
          </p>
        ))}

        {formError ? (
          <p role="alert" className="text-sm font-medium text-emergency-strong">
            {formError}
          </p>
        ) : null}
        {mutation.isError ? <ErrorState error={mutation.error} /> : null}

        <div className="flex flex-col gap-2 sm:flex-row">
          {actionable.length ? (
            <Button type="submit" disabled={mutation.isPending} data-testid="clarify-submit">
              {mutation.isPending ? t("submitting") : t("submit")}
            </Button>
          ) : null}
          <Button type="button" variant="outline" onClick={skip} disabled={mutation.isPending} data-testid="clarify-skip">
            {t("skip")}
          </Button>
        </div>
        <p className="text-xs text-muted-foreground">{t("skipHelp")}</p>
      </form>
    </Card>
  );
}
