// Public diagnostic endpoint only. No account bindings, catalog, cookies or credentials.
export default {async fetch(request,env){
 const url=new URL(request.url);
 if(!["GET","HEAD"].includes(request.method))return new Response("Method not allowed",{status:405});
 const headers={"Cache-Control":"no-store","Content-Type":"application/json","X-Content-Type-Options":"nosniff"};
 if(url.pathname==="/health")return new Response(request.method==="HEAD"?null:JSON.stringify({status:"ok",scope:"isolated-diagnostic",accounts:false,production:false}),{headers});
 if(url.pathname==="/")return new Response("Stream Now isolated diagnostic",{headers:{"Cache-Control":"no-store","Content-Type":"text/plain"}});
 return new Response("Not found",{status:404,headers});
}};
