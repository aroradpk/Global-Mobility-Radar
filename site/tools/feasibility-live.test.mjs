// Explicit ephemeral evaluation, skipped in routine CI. No customer data.
import {readFileSync} from "node:fs";
import {it,expect} from "vitest";
import {parseLocalJobs} from "../src/localJobs";
import {personaReport} from "../src/engine/feasibilityPersonas";
const input=process.env.GMR_FEASIBILITY_SNAPSHOT;
it.skipIf(!input)("report actual permitted source observation for three synthetic profiles",()=>{
 const snapshot=parseLocalJobs(readFileSync(input,"utf8"));
 expect(snapshot.jobs.every(j=>j.id.startsWith("government:se:jobsearch:"))).toBe(true);
 const result=personaReport(snapshot,"SE",snapshot.generatedAt.slice(0,10),Date.now());
 console.log("LIVE_PERSONA_REPORT "+JSON.stringify({observedAt:snapshot.generatedAt,observed:snapshot.jobs.length,personas:result}));
 expect(result).toHaveLength(3);
});
