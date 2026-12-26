/* Bid Desk v27 — better BNB on hard tenders: numbered PQ clauses from the T247 summary, Marathi / Hindi RFP detection */
(function(){
const clean=s=>String(s||'').replace(/\[p\.\d+\]/g,' ').replace(/[ \t]+/g,' ').replace(/\s*\n\s*/g,' ').replace(/(\w)- (\w)/g,'$1-$2').trim();
window.pqNumbered=function(elig){if(!elig)return[];const parts=(' '+elig).split(/\s(?=\d{1,2}\.\d{1,2}(?:\.\d{1,2})?\s+[A-Z(])/).map(p=>p.trim()).filter(Boolean);
 const rows=[];let major=null;
 parts.forEach(p=>{const m=p.match(/^(\d{1,2})\.(\d{1,2}(?:\.\d{1,2})?)\s*([\s\S]*)$/);if(!m)return;if(major===null)major=m[1];if(m[1]!==major)return;
  const no=m[1]+'.'+m[2];let tx=clean(m[3]).replace(/\s+\d{1,2}\s+[A-Z][\w ]{2,40}(\([^)]*\))?\s*$/,'').replace(/\s*Note:\s*$/i,'');if(!tx)return;rows.push({no,tx})});
 /* drop a parent heading when its sub-clauses follow (5.11 → 5.11.1, 5.11.2), but keep its words in front of the first child */
 const out=[];rows.forEach((r,i)=>{const kids=rows.filter(k=>k.no.startsWith(r.no+'.'));if(kids.length&&r.tx.length<160){kids[0].head=r.tx;return}out.push(r)});
 return out.map(r=>{const req=(r.head?r.head+' ':'')+r.tx;const lo=req.toLowerCase();let p;
  if(/tender fee|emd|earnest money/.test(lo)&&req.length<120)p={c:'Tender fee / EMD',st:'Met',our:'Paid online with the bid (ask Accounts)'};
  else if(/reserves the right|will be considered valid|upload self-attested|technically and professionally|incomplete tenders/.test(lo))p={c:'Note',st:'Met',our:'Noted'};
  else if(/goods? and service tax|\bgst\b|\bpan\b/.test(lo)&&req.length<160)p={c:'Registration',st:'Met',our:'Nascent PAN / GST registration available'};
  else if(/provident fund|employee(s)? state insur|\bepf\b|\besic\b/.test(lo))p={c:'Registration',st:'Met',our:'Nascent PF / ESIC registration (HR)'};
  else if(/income tax return|\bitr\b/.test(lo))p={c:'ITR',st:'Met',our:'ITR copies of the last 3 FY (Accounts)'};
  else if(/workm[ae]n('s)? compensation|insurance/.test(lo))p={c:'Insurance',st:'Fix by query',our:'Workmen compensation policy: check with HR, arrange before submission'};
  else if(/proprietorship|private limited|public limited|partnership firm|registration certificate|companies act/.test(lo)&&!/experience|turnover/.test(lo))p={c:'Registration',st:'Met',our:'Nascent: Private Limited Company, incorporated 2006 (CIN)'};
  else if(/completion certificate|work order|orders are required|developed a computer application|experience/.test(lo)&&!/turnover/.test(lo)){p=checkPQ({c:'Other',req:'Experience: '+req,our:'',st:'Fix by query'});p.c='Similar work';if(!p.our){p.judge=true;p.our='Check Nascent past projects against this exact count / type'}}
  else p=checkPQ({c:'Other',req,our:'',st:'Fix by query'});
  return{...p,req,lines:[req],page:'T247 summary — cl. '+r.no}})};
window.nonEnglish=function(txt){if(!txt)return'';let best='',bl=0;txt.split(/\n(?==== )/).forEach(sec=>{const h=sec.slice(0,120);if(/Tender Summary|\.html?\b|Basic Details/i.test(h))return;const dv=(sec.match(/[\u0900-\u097F]/g)||[]).length;const lat=(sec.match(/[A-Za-z]/g)||[]).length;if(sec.length>3000&&dv>lat*.8&&sec.length>bl){bl=sec.length;best=/ळ|आहे|करणे|यांचे|परिषद|वाजता/.test(sec)?'Marathi':'Hindi'}});return best};
})();
