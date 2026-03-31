const fs=require('fs'); 
const s=fs.readFileSync('frontend/app/dashboard/page.tsx','utf8'); 
console.log('len',s.length); 
console.log(s.slice(0,300)); 
