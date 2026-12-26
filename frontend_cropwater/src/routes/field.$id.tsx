import { createFileRoute } from "@tanstack/react-router";
import { FieldDetailView } from "@/components/field/FieldDetailView";
export const Route=createFileRoute("/field/$id")({component:Page});
function Page(){const {id}=Route.useParams();const n=Number(id);return Number.isFinite(n)&&n>0?<div className="mx-auto max-w-5xl px-4 py-6 sm:px-6"><div className="mb-4"><p className="text-xs font-semibold uppercase tracking-[.16em] text-primary">Field intelligence</p><h1 className="mt-1 text-2xl font-semibold">Field {n}</h1></div><FieldDetailView id={n} layout="page"/></div>:<div className="p-8">Invalid field ID.</div>}
