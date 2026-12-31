"use strict";
const origin=window.location.origin;
function notify(type,fields) {
 window.parent.postMessage({isStreamlitMessage:true,type,...fields},origin);
}
function report(text) {
 const box=document.getElementById("status");
 box.textContent=text;
 notify("streamlit:setFrameHeight",{height:text?box.offsetHeight+3:0});
}
function write(data) {
 const secure = location.protocol === "https:";
 if (!secure && !["localhost","127.0.0.1","[::1]"].includes(location.hostname)) return;
 let local=false, cookie=false;
 try {
  if(data.token) localStorage.setItem(data.storage_name,data.token);
  else {
   localStorage.removeItem(data.storage_name);
   if (data.main) localStorage.removeItem(data.journal);
  }
  local=localStorage.getItem(data.storage_name)===(data.token || null);
 } catch {}
 if(data.main) {
  try {
   const base=data.storage_name+"="+data.token+"; Path=/; Max-Age="+data.age;
   const suffix=secure?"; Secure; SameSite=None; Partitioned":"; SameSite=Lax";
   if(secure && !data.token) document.cookie=base+"; Secure; SameSite=Lax";
   document.cookie=base+suffix;
   cookie=document.cookie.split("; ").some(x=>x.startsWith(data.storage_name+"=") && (!data.token || x===data.storage_name+"="+data.token));
  } catch {}
 }
 if(!data.token) {
  if(!local || cookie) report("Chưa xác nhận được việc xóa phiên. Hãy xóa dữ liệu trang trên máy dùng chung.");
 } else if(local) {
  report(data.main?"Đã lưu đăng nhập trên trình duyệt này.":"Đã lưu đăng nhập nhật ký trên trình duyệt này.");
 } else if(cookie) {
  report("Chỉ lưu được cookie. Bộ nhớ trang bị chặn nên không thể ghi nhớ riêng nhật ký.");
 } else {
  report("Không lưu được đăng nhập. Hãy kiểm tra quyền lưu dữ liệu của trang trong trình duyệt.");
 }
}
function read(data) {
 let token="", blocked=false;
 try { token=localStorage.getItem(data.storage_name) || ""; } catch { blocked=true; }
 if(!token && data.main) {
  try {
   const prefix=data.storage_name+"=";
   token=document.cookie.split("; ").find(x=>x.startsWith(prefix))?.slice(prefix.length) || "";
  } catch {}
 }
 if(token) {
  report("Đang kiểm tra đăng nhập đã lưu…");
  notify("streamlit:setComponentValue",{value:token,dataType:"json"});
  return;
 }
 report(blocked
  ? "Trình duyệt đang chặn bộ nhớ của trang này."
  : data.main
   ? "Không tìm thấy đăng nhập đã lưu trong trình duyệt này."
   : "Chưa có đăng nhập nhật ký đã lưu trong trình duyệt này.");
}
let rendered=false;
window.addEventListener("message",event=>{
 if(event.source!==window.parent || event.origin!==origin || event.data?.type!=="streamlit:render") return;
 if(rendered) return;
 rendered=true;
 const data=event.data.args;
 if(data.action==="write") write(data);
 if(data.action==="read") read(data);
});
notify("streamlit:componentReady",{apiVersion:1});
for(const delay of [250,1000,3000]) {
 setTimeout(()=>{if(!rendered) notify("streamlit:componentReady",{apiVersion:1});},delay);
}
