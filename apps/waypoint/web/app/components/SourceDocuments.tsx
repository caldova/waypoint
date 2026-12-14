import { createContext, useContext, useEffect, useState } from "react";
import { useOutletContext } from "react-router";
import { authFetch } from "../../lib/msalAuth";

/**
 * Bundled source documents served by the offline local bundle (`/api/source-documents`).
 * Citations whose `source_ref` is in the index open the bundled text instead of OneLake.
 */
export interface SourceDocumentEntry {
  ref: string;
  title: string;
  media_type: string;
}

export interface SourceDocumentContent extends SourceDocumentEntry {
  text: string;
}

export interface SourceDocumentsValue {
  lookup: (ref: string | null | undefined) => SourceDocumentEntry | null;
  open: (ref: string) => void;
}

const SourceDocumentsContext = createContext<SourceDocumentsValue>({
  lookup: () => null,
  open: () => {},
});

export const SourceDocumentsProvider = SourceDocumentsContext.Provider;

export function useSourceDocuments(): SourceDocumentsValue {
  return useContext(SourceDocumentsContext);
}

export function normalizeSourceRef(ref: string): string {
  return ref.trim().split("#", 1)[0] ?? "";
}

/** Loads the bundled-document index when the root loader enables the local bundle. */
export function useSourceDocumentIndex(
  ready: boolean,
): Map<string, SourceDocumentEntry> {
  const context = useOutletContext<
    { env?: { localBundle?: boolean } } | undefined
  >();
  const enabled = Boolean(context?.env?.localBundle) && ready;
  const [index, setIndex] = useState<Map<string, SourceDocumentEntry>>(
    () => new Map(),
  );

  useEffect(() => {
    if (!enabled) {
      return;
    }
    let cancelled = false;
    void (async () => {
      try {
        const response = await authFetch("/api/source-documents/index");
        if (!response.ok) {
          return;
        }
        const entries = (await response.json()) as SourceDocumentEntry[];
        if (!cancelled) {
          setIndex(new Map(entries.map((entry) => [entry.ref, entry])));
        }
      } catch {
        // No bundle index: citations keep their default rendering.
      }
    })();
    return () => {
      cancelled = true;
    };
  }, [enabled]);

  return index;
}

export async function fetchSourceDocument(
  ref: string,
): Promise<SourceDocumentContent> {
  const response = await authFetch(
    `/api/source-documents?ref=${encodeURIComponent(ref)}`,
  );
  if (!response.ok) {
    throw new Error(response.statusText || String(response.status));
  }
  return (await response.json()) as SourceDocumentContent;
}

export async function fetchSourceDocumentBlobUrl(ref: string): Promise<string> {
  const response = await authFetch(
    `/api/source-documents/raw?ref=${encodeURIComponent(ref)}`,
  );
  if (!response.ok) {
    throw new Error(response.statusText || String(response.status));
  }
  return URL.createObjectURL(await response.blob());
}

/** Plain-text view of a bundled Markdown document: drops markup and the repeated source-ref line. */
export function readableSourceText(text: string): string {
  return text
    .replace(/\*\*/g, "")
    .replace(/^#{1,6}\s+/gm, "")
    .replace(/^Source ref:.*\n\n?/gm, "");
}
