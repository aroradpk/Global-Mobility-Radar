import type {Job} from "../types";
import type {LocalEvidence} from "../localJobs";

// Imported excerpts are not independent verification. Restrictive or conditional
// context wins; a missing phrase never establishes employer willingness.
export const contexts:Record<string,{mechanism:string;source:string;reviewed:string}>={
 DE:{mechanism:"Qualifying job offer; applicant visa process and employer employment documentation. Check the applicable route, including professionally experienced workers.",source:"https://www.make-it-in-germany.com/en/visa-recognition/visa-types/professionally-experienced-workers",reviewed:"2026-11-29"},
 SE:{mechanism:"Employer initiates the ordinary work permit application. Confirm employer participation, employment terms and applicable requirements.",source:"https://www.migrationsverket.se/en/you-want-to-apply/work/employee-or-self-employed/employees.html",reviewed:"2026-11-29"},
 NL:{mechanism:"Highly skilled migrant route requires recognised sponsor; other routes differ. Confirm exact employer identity and role-specific participation.",source:"https://ind.nl/en/residence-permits/work/highly-skilled-migrant",reviewed:"2026-11-29"}
};
const overseas=/\b(?:overseas|international) applicants? (?:are )?(?:welcome|accepted)|\b(?:we welcome|we accept) (?:applications|applicants) from abroad\b/i;
const participation=/\b(?:we (?:will|can|offer|provide) (?:help with |support for )?(?:the )?work permit (?:application|support|assistance)|work permit (?:support|assistance) (?:is )?(?:available|provided)|we (?:will|can) initiate (?:your|the) work permit)\b/i;
const explicit=/\b(?:visa sponsorship (?:is )?(?:available|offered|provided)|we (?:offer|provide) visa sponsorship|we (?:will|can) sponsor (?:your |work )?visas?)\b/i;
const caveat=/\b(?:if|unless|only|subject to|depending|may|might|not|no|cannot|can't|without|unavailable|except|eligible)\b/i;
const restrict=/\b(?:must (?:already )?(?:have|hold|possess|be)|existing|current|valid|citizenship|citizens? only|clearance|residents? only|right to work|authori[sz]ation required)\b/i;
const refusal=/\b(?:no (?:visa|immigration) sponsorship|(?:cannot|can't|not|won't|will not) (?:offer|provide|support|sponsor)|sponsorship is not)\b/i;
export function workAuthorization(job:Job,e:LocalEvidence|undefined,fresh:boolean){
 const country=job.countries.length===1?job.countries[0]:"";
 const context=contexts[country];
 const p=fresh?e?.positive??"":"",n=fresh?e?.negative??"":"",r=fresh?e?.relocation??"":"";
 const restriction=n?(restrict.test(n)?"restriction_wording":refusal.test(n)?"sponsorship_refusal":"restriction_unclear"):"unknown";
 const clear=!!p&&!n&&!caveat.test(p);
 const sponsorship=clear&&job.visa==="explicit"&&explicit.test(p)?"explicit_wording":p?"conditional_or_unclear":"unknown";
 const willingness=clear&&overseas.test(p)?"overseas_wording":sponsorship==="explicit_wording"?"sponsorship_wording":p?"unclear":"unknown";
 const involvement=clear&&participation.test(p)?"participation_wording":sponsorship==="explicit_wording"?"sponsorship_wording":"unknown";
 return {context,country,restriction,sponsorship,willingness,involvement,registration:job.registerIn.includes(country)?"imported_unverified":"unknown",relocation:!!r,positive:p,negative:n};
}
