"use client";

import { useState } from "react";
import { useTranslations } from "next-intl";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { CheckCircle2, CircleSlash, Database, ShieldCheck, Trash2, UserX } from "lucide-react";
import { PageHeader } from "@/components/common/page-header";
import { ErrorState, LoadingBlock } from "@/components/common/states";
import { FieldMessage } from "@/components/common/form-error";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card } from "@/components/ui/card";
import { Dialog, DialogContent, DialogDescription, DialogFooter, DialogHeader, DialogTitle } from "@/components/ui/dialog";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { api } from "@/lib/api/endpoints";
import { hardNavigate } from "@/lib/navigation";
import type { ConsentType } from "@/lib/api/types";

const REVOCABLE: ConsentType[] = ["medical_data_processing", "ai_processing", "location_use"];
const RECORDED: ConsentType[] = ["terms_of_use", "privacy_policy", "research_prototype_acknowledgement"];

type DeleteKind = "medical" | "account";

function ConfirmDeleteDialog({
  kind,
  onClose,
}: {
  kind: DeleteKind | null;
  onClose: () => void;
}) {
  const t = useTranslations("privacySettings");
  const tc = useTranslations("common");
  const queryClient = useQueryClient();
  const [typed, setTyped] = useState("");
  const [mismatch, setMismatch] = useState(false);
  const [result, setResult] = useState<string | null>(null);

  const mutation = useMutation({
    mutationFn: async (k: DeleteKind) => {
      if (k === "medical") return api.deleteMedicalData();
      await api.deleteAccount();
      return null;
    },
    onSuccess: (res, k) => {
      if (k === "account") {
        queryClient.clear();
        hardNavigate("/");
        return;
      }
      void queryClient.invalidateQueries();
      setResult(t("deleteMedicalDone", { count: res?.deleted_reports ?? 0 }));
    },
  });

  function close() {
    if (mutation.isPending) return;
    setTyped("");
    setMismatch(false);
    setResult(null);
    mutation.reset();
    onClose();
  }

  function confirm(e: React.FormEvent) {
    e.preventDefault();
    if (typed !== "DELETE") {
      setMismatch(true);
      return;
    }
    if (kind) mutation.mutate(kind);
  }

  return (
    <Dialog open={kind !== null} onOpenChange={(open) => !open && close()}>
      <DialogContent closeLabel={tc("close")} data-testid="confirm-delete-dialog">
        <DialogHeader>
          <DialogTitle>{kind === "account" ? t("confirmTitleAccount") : t("confirmTitleMedical")}</DialogTitle>
          <DialogDescription>{kind === "account" ? t("deleteAccountBody") : t("deleteMedicalBody")}</DialogDescription>
        </DialogHeader>
        {result ? (
          <>
            <p role="status" className="flex items-center gap-2 font-medium text-success-strong">
              <CheckCircle2 className="size-5" aria-hidden />
              {result}
            </p>
            <DialogFooter>
              <Button onClick={close}>{tc("close")}</Button>
            </DialogFooter>
          </>
        ) : (
          <form onSubmit={confirm} className="space-y-4" noValidate>
            <p className="text-sm font-medium">{t("confirmBody")}</p>
            <div className="space-y-1.5">
              <Label htmlFor="delete-confirm">{t("confirmLabel")}</Label>
              <Input
                id="delete-confirm"
                value={typed}
                onChange={(e) => {
                  setTyped(e.target.value);
                  setMismatch(false);
                }}
                autoComplete="off"
                autoCapitalize="characters"
                spellCheck={false}
                aria-invalid={mismatch}
                aria-describedby={mismatch ? "delete-confirm-error" : undefined}
                data-testid="delete-confirm-input"
              />
              <FieldMessage id="delete-confirm-error">{mismatch ? t("confirmMismatch") : null}</FieldMessage>
            </div>
            {mutation.isError ? <ErrorState error={mutation.error} /> : null}
            <DialogFooter>
              <Button type="button" variant="outline" onClick={close} disabled={mutation.isPending}>
                {tc("cancel")}
              </Button>
              <Button type="submit" variant="destructive" disabled={mutation.isPending || typed !== "DELETE"} data-testid="delete-confirm-submit">
                <Trash2 aria-hidden />
                {mutation.isPending ? tc("deleting") : t("confirmButton")}
              </Button>
            </DialogFooter>
          </form>
        )}
      </DialogContent>
    </Dialog>
  );
}

export function PrivacySettingsView() {
  const t = useTranslations("privacySettings");
  const queryClient = useQueryClient();
  const [deleteKind, setDeleteKind] = useState<DeleteKind | null>(null);
  const [announcement, setAnnouncement] = useState("");
  const consents = useQuery({ queryKey: ["consents"], queryFn: () => api.consents() });
  const toggle = useMutation({
    mutationFn: ({ type, granted }: { type: ConsentType; granted: boolean }) => api.setConsent(type, granted),
    onSuccess: (data) => {
      queryClient.setQueryData(["consents"], data);
      void queryClient.invalidateQueries({ queryKey: ["profile"] });
      setAnnouncement(t("consentUpdated"));
    },
  });

  return (
    <div className="mx-auto max-w-3xl space-y-6">
      <PageHeader title={t("title")} description={t("subtitle")} />
      <p className="sr-only" aria-live="polite">
        {announcement}
      </p>

      <Card className="p-5 sm:p-6">
        <h2 className="flex items-center gap-2 text-base font-semibold">
          <ShieldCheck className="size-5 text-primary" aria-hidden />
          {t("consentsTitle")}
        </h2>
        <p className="mt-1 text-sm text-muted-foreground">{t("consentsBody")}</p>
        {consents.isLoading ? (
          <LoadingBlock className="mt-4" />
        ) : consents.isError ? (
          <ErrorState className="mt-4" error={consents.error} onRetry={() => void consents.refetch()} />
        ) : (
          <ul className="mt-4 divide-y divide-border">
            {[...REVOCABLE, ...RECORDED].map((type) => {
              const granted = Boolean(consents.data?.[type]);
              const revocable = REVOCABLE.includes(type);
              return (
                <li key={type} className="flex flex-col gap-3 py-4 sm:flex-row sm:items-center sm:justify-between" data-testid={`consent-row-${type}`}>
                  <div className="min-w-0">
                    <p className="font-medium">{t(`consentTypes.${type}.title`)}</p>
                    <p className="text-sm text-muted-foreground">{t(`consentTypes.${type}.body`)}</p>
                  </div>
                  <div className="flex shrink-0 items-center gap-3">
                    {granted ? (
                      <Badge variant="success">
                        <CheckCircle2 aria-hidden />
                        {t("granted")}
                      </Badge>
                    ) : (
                      <Badge variant="muted">
                        <CircleSlash aria-hidden />
                        {t("notGranted")}
                      </Badge>
                    )}
                    {revocable ? (
                      <Button
                        size="sm"
                        variant="outline"
                        disabled={toggle.isPending}
                        onClick={() => toggle.mutate({ type, granted: !granted })}
                        data-testid={`consent-toggle-${type}`}
                      >
                        {granted ? t("revoke") : t("grant")}
                      </Button>
                    ) : null}
                  </div>
                </li>
              );
            })}
          </ul>
        )}
        {toggle.isError ? <ErrorState className="mt-3" error={toggle.error} /> : null}
      </Card>

      <Card className="border-emergency/30 p-5 sm:p-6">
        <h2 className="text-base font-semibold">{t("dataTitle")}</h2>
        <div className="mt-4 space-y-5">
          <div className="flex flex-col gap-3 sm:flex-row sm:items-center sm:justify-between">
            <div className="flex items-start gap-3">
              <Database className="mt-0.5 size-5 shrink-0 text-emergency-strong" aria-hidden />
              <div>
                <p className="font-medium">{t("deleteMedicalTitle")}</p>
                <p className="text-sm text-muted-foreground">{t("deleteMedicalBody")}</p>
              </div>
            </div>
            <Button variant="outline" className="border-emergency/40 text-emergency-strong hover:bg-emergency-soft" onClick={() => setDeleteKind("medical")} data-testid="delete-medical">
              <Trash2 aria-hidden />
              {t("deleteMedicalButton")}
            </Button>
          </div>
          <div className="flex flex-col gap-3 border-t border-border pt-5 sm:flex-row sm:items-center sm:justify-between">
            <div className="flex items-start gap-3">
              <UserX className="mt-0.5 size-5 shrink-0 text-emergency-strong" aria-hidden />
              <div>
                <p className="font-medium">{t("deleteAccountTitle")}</p>
                <p className="text-sm text-muted-foreground">{t("deleteAccountBody")}</p>
              </div>
            </div>
            <Button variant="destructive" onClick={() => setDeleteKind("account")} data-testid="delete-account">
              <UserX aria-hidden />
              {t("deleteAccountButton")}
            </Button>
          </div>
        </div>
      </Card>

      <ConfirmDeleteDialog kind={deleteKind} onClose={() => setDeleteKind(null)} />
    </div>
  );
}
