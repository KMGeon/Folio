/**
 * The answer shapes of the server's own routes, from its OpenAPI document
 * (`schema.gen.ts`, made by `make api-types`). Never write these shapes by hand:
 * a field the server drops must fail here, at type check, not on the screen.
 */
import type { components } from "./schema.gen";

export type ServerSchemas = components["schemas"];
