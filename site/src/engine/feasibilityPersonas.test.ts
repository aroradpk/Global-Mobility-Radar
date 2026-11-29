import {describe,it,expect} from "vitest";
import {personaReport} from "./feasibilityPersonas";
import type {Job} from "../types";
import type {LocalJobs,LocalEvidence} from "../localJobs";
const stamp="2026-11-28T20:00:00Z",now=Date.parse(stamp)+1000,today="2026-11-28";
function make(id:string,family:Job["family"],skills:string[],country="SE"):Job{return {id,title:"Synthetic "+id,company:"Example",location:"Example",countries:[country],url:"https://example.com/"+id,posted:today,firstSeen:today,family,seniority:"unspecified",remote:0,visa:"unknown",registerIn:[],skills,langs:[],salary:""};}
function snap(jobs:Job[]):LocalJobs{const evidence=new Map<string,LocalEvidence>(jobs.map(j=>[j.id,{sourceId:"synthetic",sourceUrl:j.url,observedAt:stamp,descriptionCheckedAt:stamp,positive:"",negative:"",relocation:"",status:"unverified_lead"}]));return {jobs,evidence,generatedAt:stamp,duplicateCount:0};}
describe("Synthetic benchmark personas",()=>{
 it("separates JS, Java and data/cloud role fits without claiming sponsorship",()=>{const r=personaReport(snap([make("js","software",["javascript","react"]),make("java","software",["java","spring"]),make("data","data",["python","aws"]),make("cloud","devops",["kubernetes","azure"])]),"SE",today,now);expect(r.map(x=>x.skillOverlap)).toEqual([1,1,2]);expect(r.every(x=>x.preview?.sponsorship==="unknown")).toBe(true);});
 it("does not count vacancies from another country",()=>expect(personaReport(snap([make("js","software",["javascript"],"DE")]),"SE",today,now).every(x=>x.skillOverlap===0&&x.preview===null)).toBe(true));
});

it("expired portal deadline cannot count as review priority or verified supply",()=>{
 const j=make("expired","software",["javascript"]);
 const s=snap([j]);s.evidence.set(j.id,{...s.evidence.get(j.id)!,deadlineAt:stamp});
 const r=personaReport(s,"SE",today,now)[0];
 expect(r.statuses.deadline_elapsed).toBe(1);expect(r.preview).toBeNull();expect(r.actionableVerified).toBe(0);
});
it("open-looking portal records never count as independently verified actionable",()=>{
 const r=personaReport(snap([make("js","software",["javascript"])]),"SE",today,now)[0];
 expect(r.reviewOnly).toBe(1);expect(r.actionableVerified).toBe(0);
});
