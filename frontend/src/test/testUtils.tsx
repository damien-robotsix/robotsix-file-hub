import { render } from "@testing-library/react";
import { MemoryRouter } from "react-router-dom";
import type { ReactElement } from "react";
import type { FileMetadata, SearchResult } from "../api";

// ---------------------------------------------------------------------------
// Mock-data builders
//
// Single source of truth for mock FileMetadata / SearchResult objects used
// across the page and component tests.  Changing the shape of these types is
// now a one-place edit instead of a sweep through every test file.
// ---------------------------------------------------------------------------

export function mockFile(overrides: Partial<FileMetadata> = {}): FileMetadata {
  return {
    id: "abc-123",
    filename: "report.pdf",
    size: 2048,
    content_type: "application/pdf",
    checksum: "sha256:deadbeef",
    storage_key: "sk-1",
    created_at: "2025-01-15T10:00:00Z",
    category: "reports",
    tags: "urgent,review",
    summary: "Quarterly report",
    source: null,
    ...overrides,
  };
}

export function fakeResult(overrides: Partial<SearchResult> = {}): SearchResult {
  return {
    id: "abc-123",
    filename: "report.pdf",
    size: 2048,
    content_type: "application/pdf",
    checksum: "sha256:deadbeef",
    created_at: "2025-01-15T10:00:00Z",
    category: "reports",
    tags: "urgent,review",
    summary: "Quarterly report",
    source: null,
    relevance: 0.85,
    ...overrides,
  };
}

// ---------------------------------------------------------------------------
// renderPage
//
// Renders a page (or any component tree) inside a MemoryRouter so tests don't
// each re-implement the router scaffold.  Pass `initialEntries` for pages
// that read route state.  Pages that need explicit <Routes> mapping (e.g.
// /search, /files/:fileId) still build their own render wrapper, but they
// reuse the mock builders above.
// ---------------------------------------------------------------------------

export function renderPage(ui: ReactElement, initialEntries?: string[]) {
  return render(<MemoryRouter initialEntries={initialEntries}>{ui}</MemoryRouter>);
}