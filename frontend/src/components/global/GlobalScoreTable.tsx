"use client";

import { useRouter } from "next/navigation";
import { useMemo, useState } from "react";

import type { CountryScores } from "@/lib/api/global";

type DisplayMode = "scores" | "rankings";
type CoverageFilter = "all" | "scored" | "cov25" | "cov50";
type SortDirection = "desc" | "asc";

const TEAL_RGB = "82, 122, 120";

function numericValue(value: string | null): number | null {
  if (value === null) return null;
  const number = Number(value);
  return Number.isFinite(number) ? number : null;
}

function formatScore(value: string | null): string {
  const number = numericValue(value);
  return number === null ? "—" : number.toFixed(1);
}

type GlobalScoreTableProps = {
  countries: CountryScores[];
  domainNames: string[];
  weights: Record<string, string>;
  year: number;
  focusCode: string;
  compareCodes: string[];
};

export default function GlobalScoreTable({
  countries,
  domainNames,
  weights,
  year,
  focusCode,
  compareCodes,
}: GlobalScoreTableProps) {
  const router = useRouter();
  const [query, setQuery] = useState("");
  const [coverageFilter, setCoverageFilter] = useState<CoverageFilter>("all");
  const [displayMode, setDisplayMode] = useState<DisplayMode>("scores");
  const [sortKey, setSortKey] = useState<string>("overall");
  const [sortDir, setSortDir] = useState<SortDirection>("desc");

  const valueFor = (country: CountryScores, key: string): number | null =>
    key === "overall"
      ? numericValue(country.overall_score)
      : numericValue(
          country.domain_scores.find((entry) => entry.domain_name === key)
            ?.score ?? null,
        );

  // Ordinal ranks (1 = best) per domain and overall, among scored countries.
  const { overallRanks, domainRanks } = useMemo(() => {
    const rankMap = (entries: Array<{ code: string; value: number }>) => {
      const map = new Map<string, number>();
      [...entries]
        .sort((a, b) => b.value - a.value)
        .forEach((entry, index) => map.set(entry.code, index + 1));
      return map;
    };

    const overallEntries = countries
      .map((c) => ({
        code: c.country_code,
        value: numericValue(c.overall_score),
      }))
      .filter(
        (e): e is { code: string; value: number } => e.value !== null,
      );

    const perDomain = new Map<string, Map<string, number>>();
    for (const domain of domainNames) {
      const entries = countries
        .map((c) => ({
          code: c.country_code,
          value: valueFor(c, domain),
        }))
        .filter(
          (e): e is { code: string; value: number } => e.value !== null,
        );
      perDomain.set(domain, rankMap(entries));
    }
    return { overallRanks: rankMap(overallEntries), domainRanks: perDomain };
  }, [countries, domainNames]);

  const rows = useMemo(() => {
    const needle = query.trim().toLowerCase();
    const filtered = countries.filter((country) => {
      if (
        needle &&
        !`${country.country_name} ${country.country_code}`
          .toLowerCase()
          .includes(needle)
      ) {
        return false;
      }
      const coverage = Number(country.weighted_coverage);
      if (coverageFilter === "scored" && country.overall_score === null)
        return false;
      if (coverageFilter === "cov25" && coverage < 25) return false;
      if (coverageFilter === "cov50" && coverage < 50) return false;
      return true;
    });

    return [...filtered].sort((a, b) => {
      const av = valueFor(a, sortKey);
      const bv = valueFor(b, sortKey);
      if (av !== null && bv !== null && av !== bv) {
        return sortDir === "desc" ? bv - av : av - bv;
      }
      if (av === null && bv !== null) return 1;
      if (av !== null && bv === null) return -1;
      const ao = numericValue(a.overall_score);
      const bo = numericValue(b.overall_score);
      if (ao !== null && bo !== null && ao !== bo) return bo - ao;
      if (ao === null && bo !== null) return 1;
      if (ao !== null && bo === null) return -1;
      return a.country_name.localeCompare(b.country_name);
    });
  }, [countries, query, coverageFilter, sortKey, sortDir]);

  function toggleSort(key: string) {
    if (key === sortKey) {
      setSortDir((dir) => (dir === "desc" ? "asc" : "desc"));
    } else {
      setSortKey(key);
      setSortDir("desc");
    }
  }

  function focusCountry(code: string) {
    const params = new URLSearchParams(window.location.search);
    params.set("country", code);
    router.push(`/global?${params.toString()}`, { scroll: false });
  }

  function tint(intensity: number | null): string | undefined {
    if (intensity === null) return undefined;
    const clamped = Math.min(1, Math.max(0, intensity));
    return `rgba(${TEAL_RGB}, ${(0.05 + clamped * 0.22).toFixed(3)})`;
  }

  function sortArrow(key: string): string {
    if (sortKey !== key) return "";
    return sortDir === "desc" ? " ↓" : " ↑";
  }

  function headerCell(key: string, label: string, note?: string) {
    return (
      <th
        key={key}
        scope="col"
        aria-sort={
          sortKey === key
            ? sortDir === "desc"
              ? "descending"
              : "ascending"
            : undefined
        }
      >
        <button
          type="button"
          className="sort-button"
          onClick={() => toggleSort(key)}
          aria-label={`Sort by ${label}`}
        >
          {label}
          {sortArrow(key)}
        </button>
        {note ? <span className="weight-note">{note}</span> : null}
      </th>
    );
  }

  return (
    <>
      <div className="perf-table-controls">
        <label className="perf-search">
          <span className="visually-hidden">Search countries</span>
          <input
            type="search"
            value={query}
            onChange={(event) => setQuery(event.target.value)}
            placeholder="Search countries… (name or ISO code)"
            aria-label="Search countries by name or ISO code"
          />
        </label>
        <label className="perf-filter">
          <span>Filter</span>
          <select
            value={coverageFilter}
            onChange={(event) =>
              setCoverageFilter(event.target.value as CoverageFilter)
            }
            aria-label="Filter countries by weighted coverage"
          >
            <option value="all">All countries</option>
            <option value="scored">Scored only</option>
            <option value="cov25">Coverage ≥ 25%</option>
            <option value="cov50">Coverage ≥ 50%</option>
          </select>
        </label>
        <nav className="mode-toggle" aria-label="Table display mode">
          <button
            type="button"
            className={displayMode === "scores" ? "mode-tab is-active" : "mode-tab"}
            aria-current={displayMode === "scores" ? "true" : undefined}
            onClick={() => setDisplayMode("scores")}
          >
            Scores
          </button>
          <button
            type="button"
            className={
              displayMode === "rankings" ? "mode-tab is-active" : "mode-tab"
            }
            aria-current={displayMode === "rankings" ? "true" : undefined}
            onClick={() => setDisplayMode("rankings")}
          >
            Rankings
          </button>
        </nav>
        <span className="table-count" aria-live="polite">
          Showing {rows.length} of {countries.length} countries
        </span>
      </div>

      <div
        className="table-scroll score-table-wrap"
        role="region"
        aria-label={`Global country performance for ${year}`}
        tabIndex={0}
      >
        <table className="score-table">
          <thead>
            <tr>
              <th scope="col">Country</th>
              {domainNames.map((domain) =>
                headerCell(
                  domain,
                  domain,
                  weights[domain] ? `${weights[domain]}% weight` : undefined,
                ),
              )}
              {headerCell("overall", "Overall", "100% weight")}
            </tr>
          </thead>
          <tbody>
            {rows.length ? (
              rows.map((country) => {
                const overall = numericValue(country.overall_score);
                const overallRank = overallRanks.get(country.country_code);
                const overallIntensity =
                  overall !== null
                    ? displayMode === "scores"
                      ? overall / 10
                      : overallRank && overallRanks.size > 1
                        ? 1 - (overallRank - 1) / (overallRanks.size - 1)
                        : 1
                    : null;
                const isSelected =
                  country.country_code === focusCode ||
                  compareCodes.includes(country.country_code);
                return (
                  <tr
                    key={country.country_code}
                    className={isSelected ? "selected-row" : undefined}
                  >
                    <th scope="row">
                      <button
                        type="button"
                        className="country-link"
                        onClick={() => focusCountry(country.country_code)}
                        aria-label={`Focus ${country.country_name}`}
                      >
                        {country.country_name}{" "}
                        <span className="table-unit">
                          {country.country_code}
                        </span>
                        {country.country_code === focusCode && (
                          <span className="table-unit"> · focus</span>
                        )}
                        {country.country_code !== focusCode &&
                          compareCodes.includes(country.country_code) && (
                            <span className="table-unit"> · comparing</span>
                          )}
                      </button>
                    </th>
                    {domainNames.map((domain) => {
                      const score = valueFor(country, domain);
                      if (score === null) {
                        return (
                          <td key={domain}>
                            <span className="table-unit">—</span>
                          </td>
                        );
                      }
                      const rank = domainRanks
                        .get(domain)
                        ?.get(country.country_code);
                      const total = domainRanks.get(domain)?.size ?? 0;
                      const intensity =
                        displayMode === "scores"
                          ? score / 10
                          : rank && total > 1
                            ? 1 - (rank - 1) / (total - 1)
                            : 1;
                      return (
                        <td
                          key={domain}
                          style={{ backgroundColor: tint(intensity) }}
                        >
                          {displayMode === "scores"
                            ? score.toFixed(1)
                            : `#${rank ?? "—"}`}
                        </td>
                      );
                    })}
                    <td
                      className="overall-cell"
                      style={{ backgroundColor: tint(overallIntensity) }}
                    >
                      {overall === null ? (
                        "—"
                      ) : displayMode === "scores" ? (
                        <>
                          <strong>{overall.toFixed(1)}</strong>{" "}
                          <span className="table-unit">
                            (#{overallRank ?? "—"},{" "}
                            {formatScore(country.weighted_coverage)}% cov.)
                          </span>
                        </>
                      ) : (
                        <>
                          <strong>#{overallRank ?? "—"}</strong>{" "}
                          <span className="table-unit">
                            ({overall.toFixed(1)},{" "}
                            {formatScore(country.weighted_coverage)}% cov.)
                          </span>
                        </>
                      )}
                    </td>
                  </tr>
                );
              })
            ) : (
              <tr>
                <td colSpan={domainNames.length + 2}>
                  No countries match your search or filter.
                </td>
              </tr>
            )}
          </tbody>
        </table>
      </div>
    </>
  );
}
