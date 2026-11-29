import type {Answers,Family,Profile} from "../types";
import type {LocalJobs} from "../localJobs";
import {assessJobOpportunities} from "./opportunityIntelligence";
import {blankPolicyLedger} from "./policyReview";

const personas:{id:string;years:number;skills:string[];families:Family[];level:Profile["level"]}[]=[
 {id:"A",years:8,skills:["javascript","typescript","react","node","sql"],families:["software"],level:"senior"},
 {id:"B",years:5,skills:["java","spring","sql","docker"],families:["software"],level:"mid"},
 {id:"C",years:7,skills:["python","sql","aws","azure","docker","kubernetes"],families:["data","devops"],level:"senior"}
];
export function personaReport(snapshot:LocalJobs,country:string,today:string,now:number){
 const selected={...snapshot,jobs:snapshot.jobs.filter(j=>j.countries.length===1&&j.countries[0]===country)};
 const policy=blankPolicyLedger();
 return personas.map(p=>{
  const profile:Profile={skills:p.skills,years:p.years,level:p.level,degree:"bachelor",certs:[],languages:[{code:"en",level:"fluent"}],families:p.families,titles:[],textLength:0};
  const results=p.families.flatMap(family=>{
   const answers:Answers={citizenships:["IN"],livesIn:"IN",targets:[country],priorities:[],direction:"stay",family,niche:"",learnLanguage:"maybe",hoursPerWeek:5,budget:"medium",horizon:12,withFamily:false};
   return assessJobOpportunities(selected,profile,answers,policy,today,now);
  });
  const unique=[...new Map(results.map(r=>[r.job.id,r])).values()];
  const overlap=unique.filter(r=>r.match.matchedSkills.length>0);
  const statuses=Object.fromEntries(["review_priority","pathway_review","evidence_needed","stale_or_unknown","salary_review","language_review","excluded","deadline_elapsed"].map(s=>[s,overlap.filter(r=>r.status===s).length]));
  const eligible=overlap.filter(r=>["review_priority","pathway_review"].includes(r.status)).sort((a,b)=>Number(b.status==="review_priority")-Number(a.status==="review_priority")||b.match.score-a.match.score);
  const top=eligible[0];
  return {persona:p.id,country,familyMatches:unique.length,skillOverlap:overlap.length,statuses,
   actionableVerified:0, // imported portal data cannot independently establish employer-open status or permit participation
   reviewOnly:eligible.length,
   explicit:overlap.filter(r=>r.sponsor.state==="explicit_wording").length,
   willingnessUnknown:overlap.filter(r=>r.authorization.willingness==="unknown").length,
   preview:top?{title:top.job.title,company:top.job.company,url:top.job.url,source:top.authorization.context?.source,observedAt:selected.evidence.get(top.job.id)?.observedAt,matchedSkills:top.match.matchedSkills,sponsorship:top.sponsor.state,willingness:top.authorization.willingness,participation:top.authorization.involvement,restriction:top.authorization.restriction,action:top.action,notice:"Evaluation-only government portal lead; employer listing, contract, actual permit willingness and all requirements remain unverified."}:null};
 });
}
