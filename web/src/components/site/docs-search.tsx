"use client";

import { CommandPalette, CommandPaletteInput, useCommandPaletteContext } from "@astryxdesign/core/CommandPalette";
import { Kbd } from "@astryxdesign/core/Kbd";
import type { SearchSource, SearchableItem } from "@astryxdesign/core/Typeahead";
import { Search } from "lucide-react";
import { useRouter } from "next/navigation";
import { useEffect, useState } from "react";

import { docLink, type DocLink } from "@/lib/site/docs";
import { preview, searchDocs, type SearchEntry } from "@/lib/site/search";

type Hit = SearchableItem<{ detail: string }>;

/** What the box offers before anything is typed. */
const SUGGESTED: DocLink[] = ["quickstart", "claude-code", "mcp", "how-it-works", "search-memory", "troubleshooting"].map(docLink);

let index: Promise<SearchEntry[]> | null = null;
/** The text of every doc, fetched once, on the first search. A failed fetch is tried again next time. */
function loadIndex(): Promise<SearchEntry[]> {
  index ??= import("@/lib/site/search-index")
    .then((m) => m.buildSearchIndex())
    .catch((error: unknown) => {
      index = null;
      throw error;
    });
  return index;
}

const SOURCE: SearchSource<Hit> = {
  bootstrap: () => SUGGESTED.map((d) => ({ id: d.href, label: d.label, auxiliaryData: { detail: d.description } })),
  search: async (query) =>
    searchDocs(await loadIndex(), query).map((entry) => ({
      id: entry.href,
      label: entry.heading ? `${entry.page} › ${entry.heading}` : entry.page,
      auxiliaryData: { detail: preview(entry, query) },
    })),
};

/** The docs' search: a button in the tab row, or ⌘K / Ctrl+K anywhere in the docs. */
export function DocsSearch() {
  const router = useRouter();
  const [open, setOpen] = useState(false);

  useEffect(() => {
    const onKey = (event: KeyboardEvent) => {
      if (event.key.toLowerCase() !== "k" || !(event.metaKey || event.ctrlKey) || event.altKey || event.shiftKey) return;
      event.preventDefault();
      setOpen(true);
    };
    document.addEventListener("keydown", onKey);
    return () => document.removeEventListener("keydown", onKey);
  }, []);

  return (
    <>
      <button
        type="button"
        aria-label="문서 검색"
        aria-keyshortcuts="Meta+K Control+K"
        onClick={() => setOpen(true)}
        className="flex h-8 shrink-0 items-center gap-2 rounded-[5px] border border-line-strong px-2.5 text-sm text-fg-muted outline-none transition-colors hover:border-fg-muted hover:text-fg focus-visible:ring-2 focus-visible:ring-fg md:w-56"
      >
        <Search aria-hidden className="size-4" />
        <span aria-hidden className="max-md:hidden">
          문서 검색
        </span>
        <span aria-hidden className="ml-auto max-md:hidden">
          <Kbd keys="mod+k" />
        </span>
      </button>
      <CommandPalette<Hit>
        isOpen={open}
        onOpenChange={setOpen}
        label="문서 검색"
        searchSource={SOURCE}
        input={<SearchInput />}
        emptySearchText="맞는 문서가 없습니다. 다른 말로 찾아보세요."
        onValueChange={(href) => {
          setOpen(false);
          router.push(href);
        }}
        renderItem={(item) => (
          <span className="block min-w-0 py-0.5">
            <span className="block truncate text-base font-medium">{item.label}</span>
            <span className="block truncate text-sm text-fg-muted">{item.auxiliaryData?.detail}</span>
          </span>
        )}
      />
    </>
  );
}

/** The query field. The best match is picked from the start, so Enter alone opens it. */
function SearchInput() {
  const palette = useCommandPaletteContext();
  const pickFirst =
    palette !== null && !palette.isBusy && palette.search.trim() !== "" &&
    palette.selectableItems.length > 0 && palette.highlightedIndex < 0;
  const highlight = palette?.setHighlightedIndex;
  useEffect(() => {
    if (pickFirst) highlight?.(0);
  }, [pickFirst, highlight]);
  return <CommandPaletteInput label="찾을 말" placeholder="찾을 말을 적으세요" />;
}
