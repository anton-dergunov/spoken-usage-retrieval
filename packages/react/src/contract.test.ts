// @vitest-environment node
/**
 * Fails when the client and the service's checked-in HTTP contract drift apart.
 *
 * The client's types are written by hand, so nothing else ties them to `docs/openapi-v1.json`.
 * This reads the contract and checks the routes the client calls, and the response fields the
 * client and player read, with the types they assume.
 */
import { readFileSync } from "node:fs";
import { describe, expect, it } from "vitest";

type Schema = {
  $ref?: string;
  type?: string;
  anyOf?: Schema[];
  items?: Schema;
  properties?: Record<string, Schema>;
  required?: string[];
  enum?: unknown[];
};

const contract = JSON.parse(
  readFileSync(new URL("../../../docs/openapi-v1.json", import.meta.url), "utf8"),
) as {
  paths: Record<string, Record<string, { responses: Record<string, { content?: Record<string, { schema: Schema }> }> }>>;
  components: { schemas: Record<string, Schema> };
};

function deref(schema: Schema): Schema {
  if (!schema.$ref) return schema;
  const name = schema.$ref.replace("#/components/schemas/", "");
  const target = contract.components.schemas[name];
  if (!target) throw new Error(`unresolved reference ${schema.$ref}`);
  return deref(target);
}

/** The schema behind `anyOf: [X, {type: "null"}]`, and whether null was allowed. */
function unwrapNullable(schema: Schema): { schema: Schema; nullable: boolean } {
  const resolved = deref(schema);
  if (!resolved.anyOf) return { schema: resolved, nullable: resolved.type === "null" };
  const others = resolved.anyOf.filter((option) => deref(option).type !== "null");
  if (others.length !== 1) throw new Error("expected anyOf of one type and null");
  return { schema: deref(others[0]), nullable: others.length !== resolved.anyOf.length };
}

function responseSchema(path: string, method: string, status: string): Schema {
  const operation = contract.paths[path]?.[method];
  if (!operation) throw new Error(`${method.toUpperCase()} ${path} is not in the contract`);
  const schema = operation.responses[status]?.content?.["application/json"]?.schema;
  if (!schema) throw new Error(`${method.toUpperCase()} ${path} has no ${status} JSON response`);
  return schema;
}

interface Field {
  required: boolean;
  nullable: boolean;
  schema: Schema;
}

/** Walk a path such as `results[].video.url` from a response schema to the field it names. */
function field(root: Schema, path: string): Field {
  let current = deref(root);
  let found: Field | undefined;
  for (const segment of path.split(".")) {
    const isArray = segment.endsWith("[]");
    const name = isArray ? segment.slice(0, -2) : segment;
    const property = current.properties?.[name];
    if (!property) throw new Error(`${path}: no property "${name}"`);
    const { schema, nullable } = unwrapNullable(property);
    found = { required: current.required?.includes(name) ?? false, nullable, schema };
    if (isArray) {
      if (schema.type !== "array" || !schema.items) throw new Error(`${path}: "${name}" is not an array`);
      current = deref(schema.items);
    } else {
      current = schema;
    }
  }
  if (!found) throw new Error(`empty field path`);
  return found;
}

type JsonType = "string" | "number" | "integer" | "boolean" | "array" | "object";

interface Expectation {
  type: JsonType;
  /** The TypeScript type admits null. A field the client treats as never null must not be nullable. */
  nullable?: boolean;
  /** The server may leave it out of `required` because it has a default. */
  optional?: boolean;
  /** Values the client's union type lists; each must be one the contract allows. */
  values?: string[];
}

function check(root: Schema, path: string, expectation: Expectation) {
  const actual = field(root, path);
  const type = actual.schema.type;
  if (expectation.type === "number") {
    expect(["number", "integer"], `${path} type`).toContain(type);
  } else {
    expect(type, `${path} type`).toBe(expectation.type);
  }
  if (!expectation.optional) expect(actual.required, `${path} required`).toBe(true);
  if (!expectation.nullable) expect(actual.nullable, `${path} nullable`).toBe(false);
  if (expectation.values) {
    expect(actual.schema.enum, `${path} enum`).toBeDefined();
    for (const value of expectation.values) expect(actual.schema.enum, `${path} enum`).toContain(value);
  }
}

const timedText = (prefix: string): Array<[string, Expectation]> => [
  [`${prefix}.text`, { type: "string" }],
  [`${prefix}.start`, { type: "number" }],
  [`${prefix}.end`, { type: "number" }],
  [`${prefix}.char_start`, { type: "integer" }],
  [`${prefix}.char_end`, { type: "integer" }],
];

const context = (prefix: string): Array<[string, Expectation]> => ["context_before", "context_after"]
  .map((name) => `${prefix}${name}`)
  .flatMap((name): Array<[string, Expectation]> => [
    [name, { type: "object", nullable: true, optional: true }],
    [`${name}.text`, { type: "string" }],
    [`${name}.start`, { type: "number" }],
    [`${name}.end`, { type: "number" }],
    [`${name}.clip_start`, { type: "number" }],
    [`${name}.clip_end`, { type: "number" }],
    ...timedText(`${name}.segments[]`),
  ]);

const video = (prefix: string): Array<[string, Expectation]> => [
  [`${prefix}.provider`, { type: "string" }],
  [`${prefix}.id`, { type: "string" }],
  [`${prefix}.url`, { type: "string" }],
  [`${prefix}.title`, { type: "string" }],
  [`${prefix}.channel`, { type: "string" }],
  [`${prefix}.regions`, { type: "array", optional: true }],
];

const searchFields: Array<[string, Expectation]> = [
  ["query", { type: "string" }],
  ["source_language", { type: "string" }],
  ["total_occurrences", { type: "integer" }],
  ["variety", { type: "string", nullable: true, optional: true }],
  ["variety_mode", { type: "string", nullable: true, optional: true, values: ["prefer", "only"] }],
  ["variety_occurrences", { type: "integer", nullable: true, optional: true }],
  ["returned", { type: "integer" }],
  ["results", { type: "array" }],
  ["results[].occurrence_id", { type: "string" }],
  ["results[].segment_id", { type: "string" }],
  ["results[].source_language", { type: "string" }],
  ["results[].sentence", { type: "string" }],
  ["results[].match_type", { type: "string", values: ["exact", "lemma"] }],
  ["results[].sentence_start", { type: "number" }],
  ["results[].sentence_end", { type: "number" }],
  ["results[].clip_start", { type: "number" }],
  ["results[].clip_end", { type: "number" }],
  ["results[].rank", { type: "integer" }],
  ["results[].score", { type: "number" }],
  ["results[].match.text", { type: "string" }],
  ["results[].match.char_start", { type: "integer" }],
  ["results[].match.char_end", { type: "integer" }],
  ["results[].segments", { type: "array" }],
  ...timedText("results[].segments[]"),
  ...context("results[]."),
  ...video("results[].video"),
];

const clipFields: Array<[string, Expectation]> = [
  ["segment_id", { type: "string" }],
  ["source_language", { type: "string" }],
  ["source_text", { type: "string" }],
  ["sentence_start", { type: "number" }],
  ["sentence_end", { type: "number" }],
  ["clip_start", { type: "number" }],
  ["clip_end", { type: "number" }],
  ["segments", { type: "array" }],
  ...timedText("segments[]"),
  ...context(""),
  ...video("video"),
  ["target_text", { type: "string", nullable: true, optional: true }],
  [
    "alignment_status",
    { type: "string", optional: true, values: ["complete", "partial", "unavailable", "failed"] },
  ],
  ["alignment_groups", { type: "array", nullable: true, optional: true }],
  ...timedText("alignment_groups[]"),
];

describe("HTTP contract", () => {
  it.each([
    ["get", "/api/v1/search"],
    ["get", "/api/v1/suggestions"],
    ["get", "/api/v1/clips/{segment_id}"],
    ["get", "/api/v1/clips"],
    ["post", "/api/v1/clips/{segment_id}/translations"],
    ["get", "/api/v1/translations/{job_id}"],
    ["delete", "/api/v1/translations/{job_id}"],
    ["post", "/api/v1/translation-batches"],
    ["get", "/api/v1/translation-batches/{batch_id}"],
    ["delete", "/api/v1/translation-batches/{batch_id}"],
    ["get", "/api/v1/status"],
    ["get", "/api/v1/statistics"],
    ["get", "/api/v1/health/live"],
    ["get", "/api/v1/health/ready"],
    ["get", "/api/v1/channels"],
    ["post", "/api/v1/channels"],
    ["patch", "/api/v1/channels/{language}/{channel_id}"],
    ["post", "/api/v1/channels/{language}/{channel_id}/enable"],
    ["post", "/api/v1/channels/{language}/{channel_id}/disable"],
  ])("serves %s %s, which the client calls", (method, path) => {
    expect(contract.paths[path]?.[method], `${method.toUpperCase()} ${path}`).toBeDefined();
  });

  const search = responseSchema("/api/v1/search", "get", "200");
  it.each(searchFields)("search response has %s", (path, expectation) => {
    check(search, path, expectation);
  });

  const clip = responseSchema("/api/v1/clips/{segment_id}", "get", "200");
  it.each(clipFields)("clip response has %s", (path, expectation) => {
    check(clip, path, expectation);
  });

  it("names the field when one is missing", () => {
    expect(() => field(search, "results[].video.no_such_field")).toThrow(
      'results[].video.no_such_field: no property "no_such_field"',
    );
  });
});
