"use client";

import { useState } from "react";

import { getArtifactDownloadUrl } from "@/lib/api";

type Props = {
  chatId: string;
  artifactId: string;
};

export function ArtifactDownloadButton({ chatId, artifactId }: Props) {
  const [busy, setBusy] = useState(false);

  async function handleDownload() {
    setBusy(true);
    try {
      const url = await getArtifactDownloadUrl(chatId, artifactId);
      if (url) window.open(url, "_blank", "noopener,noreferrer");
    } finally {
      setBusy(false);
    }
  }

  return (
    <button
      type="button"
      onClick={handleDownload}
      disabled={busy}
      className="rounded-lg border border-slate-700 px-3 py-1 text-xs font-medium text-slate-200 transition hover:border-slate-500 disabled:opacity-50"
    >
      {busy ? "Preparing…" : "Download"}
    </button>
  );
}
