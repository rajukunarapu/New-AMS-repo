import React from 'react';
import { createRoot } from 'react-dom/client';
import { MemoryRouter } from 'react-router-dom';
import axios from 'axios';
import NeoAIFullPage from './src/Components/Common/NeoAIFullPage';
import { NeoAIProvider } from './src/Context/NeoAIContext';
import { ThemeProvider } from './src/Context/ThemeContext';
import './src/Styles/NeoAIChatWidget.css';

const base = { clientName:'Example', ams:'AMS', typeofticket:'Incident', priority:'Medium', descriptionofTicket:'Login fails', _awaiting_confirmation:true };
const calls = [];
let attempts = 0;
axios.defaults.adapter = async config => {
  const req = JSON.parse(config.data);
  calls.push(req);
  let draft = req.ticket_draft || { ...base, screenshort:req.screenshort };
  let response = { success:true, response:'### AMS Ticket Creation Preview', ticket_draft:draft, action_type:'ticket_preview' };
  if (req.draft_action === 'search') response = { ...response, response:'Similar results', data:[{ticketNo:'MOCK-OLD'}], action_type:'draft_similar' };
  if (req.draft_action === 'edit') response.response += '\n\nTell me which fields to change.';
  if (req.message === 'Change priority to High') response.ticket_draft = { ...draft, priority:'High' };
  if (req.message === 'Submit') {
    attempts++;
    await new Promise(r => setTimeout(r,180));
    response = attempts === 1
      ? { ...response, success:false, error:'Mock failure', response:'Mock failure' }
      : { success:true, response:'Ticket created MOCK-42', action_type:'ticket_created' };
  }
  if (req.message === 'Cancel') response = { success:true, response:'Ticket creation cancelled', action_type:'ticket_cancelled' };
  return {data:response, status:200, statusText:'OK', headers:{}, config};
};

const fakeDraftDb = {
  close() {},
  transaction() {
    return { objectStore: () => ({
      get() {
        const request = {};
        setTimeout(() => request.onsuccess?.(), 10);
        return request;
      },
      put() {}, delete() {},
    }) };
  },
};
Object.defineProperty(window, 'indexedDB', { value: {
  open() {
    const request = {result:fakeDraftDb};
    setTimeout(() => request.onsuccess?.(), 10);
    return request;
  },
}});
createRoot(document.querySelector('#root')).render(<MemoryRouter><ThemeProvider><NeoAIProvider><NeoAIFullPage /></NeoAIProvider></ThemeProvider></MemoryRouter>);
const result = document.querySelector('#result');
const delay = ms => new Promise(r => setTimeout(r,ms));
const assert = (ok,label) => { if (!ok) throw Error(label); };
async function until(check,label) {
  for (let i=0;i<70;i++) { if (check()) return; await delay(30); }
  throw Error(label);
}
const card = () => [...document.querySelectorAll('.neoai-ams-draft')].at(-1);
const button = (label,root=document) => [...root.querySelectorAll('button')].reverse().find(b=>b.textContent.trim()===label);
const has = (label,root=document.body) => root?.textContent.includes(label);
async function type(message) {
  const el = document.querySelector('[placeholder="Ask about tickets, SLA, knowledge or contracts"]');
  Object.getOwnPropertyDescriptor(Object.getPrototypeOf(el),'value').set.call(el,message);
  el.dispatchEvent(new Event('input',{bubbles:true}));
  await delay(35);
  el.dispatchEvent(new KeyboardEvent('keydown',{key:'Enter',bubbles:true}));
  await delay(35);
}
const nativeReader=window.FileReader;
const png = 'iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAYAAAAfFcSJAAAACklEQVQIHWP4DwABAQEAG7buVgAAAABJRU5ErkJggg==';
function choose(name) {
  const file = new File([Uint8Array.from(atob(png), c=>c.charCodeAt(0))],name,{type:'image/png'});
  const input=card().querySelector('input');
  Object.defineProperty(input,'files',{value:[file],configurable:true});
  input.dispatchEvent(new Event('change',{bubbles:true}));
}
async function run() {
  await until(()=>document.querySelector('[placeholder]'),'composer');
  await delay(200);
  await type('Create a ticket for login failures');
  await until(()=>has('No attachment',card()),'no attachment');
  assert(has('Ready to submit',card()),'ready badge');
  card().style.width='300px';
  assert(getComputedStyle(card().querySelector('.neoai-draft-details')).gridTemplateColumns.split(' ').length===1,'narrow layout');
  card().style.width='500px';
  assert(getComputedStyle(card().querySelector('.neoai-draft-details')).gridTemplateColumns.split(' ').length===2,'wide layout');
  card().style.width='';
  choose('first.png');
  await until(()=>has('first.png',card()),'first screenshot');
  button('View',card()).click();
  await until(()=>document.querySelector('[role=dialog] img'),'view screenshot');
  button('Close').click();
  window.FileReader=class { readAsDataURL(){setTimeout(()=>this.onerror(),120);} };
  choose('replacement.png');
  await until(()=>card().querySelector('[role=progressbar]'),'progress');
  assert(button('Create Ticket',card()).disabled,'disable during upload');
  await until(()=>has('Could not read replacement.png',card()),'upload error');
  assert(has('first.png',card()),'keeps previous on error');
  window.FileReader=nativeReader;
  button('Retry',card()).click();
  await until(()=>has('replacement.png',card()) && !has('Could not read',card()),'retry replacement');
  button('Find Similar Tickets',card()).click();
  await until(()=>button('Continue Creating Ticket'),'similar results');
  button('Continue Creating Ticket').click();
  await until(()=>button('Edit Draft',card()) && has('replacement.png',card()),'restored draft and screenshot');
  button('Edit Draft',card()).click();
  await until(()=>has('Tell me which fields to change in chat',card()),'edit flow');
  await type('Change priority to High');
  await until(()=>has('P2 - High',card()),'edited priority');
  const submit=button('Create Ticket',card());
  submit.click(); submit.click();
  await until(()=>has('Creating Ticket',card()),'submission progress');
  await type('Submit');
  await until(()=>has('Mock failure',card()),'submission error');
  assert(attempts===1,'duplicate submission guard');
  assert(calls.filter(r=>r.message==='Submit')[0].ticket_draft.screenshort.includes(';name=replacement.png;'),'replacement submitted');
  button('Remove',card()).click();
  await until(()=>has('No attachment',card()),'remove screenshot');
  await type('Submit');
  await until(()=>has('MOCK-42'),'typed submit and ticket id');
  assert(calls.filter(r=>r.message==='Submit')[1].ticket_draft.screenshort===null,'removed attachment excluded');
  await type('Create another ticket');
  await until(()=>button('Create Ticket',card()),'second draft');
  await type('Cancel');
  await until(()=>has('Ticket creation cancelled') && !button('Create Ticket',card()),'typed cancel');
  result.textContent='PASS draft, screenshot, upload retry, navigation, editing, submit, duplicates, errors, removal, cancel, responsive CSS';
}
run().catch(error=>result.textContent='FAIL '+error.stack+' calls='+JSON.stringify(calls)+' body='+document.querySelector('#root').textContent.slice(-1800));
