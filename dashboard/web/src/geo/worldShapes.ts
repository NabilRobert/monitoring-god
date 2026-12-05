// The world as SVG paths, one per country, keyed by the two-letter code
// Cloudflare sends. Natural Earth's 110m shapes (public domain, via
// world-atlas), Equal Earth projection, Antarctica left out. Computed once,
// when the map's chunk loads.
import { geoEqualEarth, geoPath } from "d3-geo";
import type { Feature, FeatureCollection, Geometry } from "geojson";
import { feature } from "topojson-client";
import type { GeometryCollection, Topology } from "topojson-specification";
import world from "world-atlas/countries-110m.json";
import { ALPHA2_BY_ID } from "./countries";

export const WIDTH = 960;
export const HEIGHT = 440;

export interface CountryShape {
  key: string;
  /** "" for the few shapes with no code (N. Cyprus, Somaliland). */
  code: string;
  d: string;
}

type Country = Feature<Geometry, { name: string }>;

const topology = world as unknown as Topology<{ countries: GeometryCollection<{ name: string }> }>;
const all = feature(topology, topology.objects.countries) as FeatureCollection<Geometry, { name: string }>;
const ANTARCTICA = "010";
const countries: Country[] = all.features.filter((f) => f.id !== ANTARCTICA);

const projection = geoEqualEarth().fitSize([WIDTH, HEIGHT], { type: "FeatureCollection", features: countries });
const path = geoPath(projection);

function codeOf(f: Country): string {
  return ALPHA2_BY_ID.get(String(f.id ?? "")) ?? (f.properties.name === "Kosovo" ? "XK" : "");
}

export const SHAPES: CountryShape[] = countries
  .map((f) => ({ key: String(f.id ?? f.properties.name), code: codeOf(f), d: path(f) ?? "" }))
  .filter((s) => s.d);
