import { COUNTRIES, PROVINCE_COUNTRY, PROVINCES, type Country, type Facility, type Province } from "./schema.ts";

export interface Scope {
  facility: Facility | null;
  province: Province | null;
  country: Country;
}

/**
 * Reads ?facility=, ?province= and ?country= safely. A facility implies its province, a province its country.
 * With no country given: South Africa if it has any facility, otherwise the Netherlands.
 */
export function parseScope(
  params: { facility?: string; province?: string; country?: string },
  facilities: Facility[],
): Scope {
  const facility = facilities.find((f) => f.id === params.facility) ?? null;
  const province = facility
    ? facility.province
    : (PROVINCES as readonly string[]).includes(params.province ?? "")
      ? (params.province as Province)
      : null;
  const asked = (COUNTRIES as readonly string[]).includes(params.country ?? "") ? (params.country as Country) : null;
  const fallback: Country =
    facilities.some((f) => PROVINCE_COUNTRY[f.province] === "za") || facilities.length === 0 ? "za" : "nl";
  const country = province ? PROVINCE_COUNTRY[province] : (asked ?? fallback);
  return { facility, province, country };
}

/** Records or facilities inside the area shown: the province if one is picked, else the whole country. */
export function inScope(country: Country, province: Province | null) {
  return (r: { province: Province }) => (province ? r.province === province : PROVINCE_COUNTRY[r.province] === country);
}
