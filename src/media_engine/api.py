"""Authenticated read-only loopback API. The caller supplies the secret at launch."""
import os
import secrets
from fastapi import FastAPI,HTTPException,Request
from pydantic import BaseModel,Field,ConfigDict
from . import editing,library,retrieval


class Query(BaseModel):
    model_config=ConfigDict(extra="forbid",str_max_length=300)
    query:str=""
    camera:str=""
    animal:str=""
    orientation:str=""
    location:str=""
    collection:str=""
    favorites:bool=False
    talking_head:bool=False
    minimum_seconds:int=Field(0,ge=0,le=86400)
    limit:int=Field(10,ge=1,le=50)
    seconds:int=Field(4,ge=1,le=60)
    vertical:bool=False
    variety:bool=True


def create(work,token):
    if len(token)<32 or not token.isascii():
        raise ValueError("Supply a private random MIE_API_TOKEN of at least 32 ASCII characters")
    app=FastAPI(docs_url=None,redoc_url=None,openapi_url=None)
    @app.middleware("http")
    async def authorize(request:Request,call_next):
        from fastapi.responses import JSONResponse
        supplied=request.headers.get("authorization","").encode()
        if request.headers.get("origin") or not secrets.compare_digest(supplied,("Bearer "+token).encode()):
            return JSONResponse({"error":"Unauthorized"},status_code=401)
        response=await call_next(request)
        response.headers["Cache-Control"]="no-store"
        return response

    def pool(q):
        return retrieval.filters(retrieval.load(work),camera=q.camera,location=q.location,
            animal=q.animal,orientation=q.orientation,minimum_seconds=q.minimum_seconds,
            favorites=q.favorites,collection=q.collection,talking_head=q.talking_head)

    @app.get("/v1/health")
    def health():
        return {"version":1,"read_only":True}

    @app.post("/v1/search")
    def search(q:Query):
        hits=retrieval.search(work,pool(q),q.query)
        return {"version":1,"count":len(hits),"items":[retrieval.record(a) for a in hits[:q.limit]]}

    @app.post("/v1/shots")
    def shots(q:Query):
        items,brief=retrieval.parse(pool(q),q.query)
        return editing.manifest(editing.shortlist(work,items,brief,q.seconds,q.limit,q.vertical,q.variety))

    @app.get("/v1/assets/{digest}")
    def asset(digest:str):
        for a in retrieval.load(work):
            if a["sha256"]==digest:
                return dict(retrieval.record(a),notes=a.get("edit",{}).get("notes",{}).get("description"),
                            motion=a.get("motion"),observations=a.get("field",{}).get("samples",[]),
                            transcript=a.get("speech",{}).get("segments",[]))
        raise HTTPException(404,"Unknown asset")
    return app


if __name__=="__main__":
    import uvicorn
    uvicorn.run(create(library.workspace(),os.environ.get("MIE_API_TOKEN","")),
                host="127.0.0.1",port=8765,access_log=False,proxy_headers=False)
