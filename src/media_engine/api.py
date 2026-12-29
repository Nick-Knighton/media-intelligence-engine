"""Authenticated read-only loopback API. The caller supplies the secret at launch."""
import os
import secrets
from fastapi import FastAPI,HTTPException,Request
from pydantic import BaseModel,Field,ConfigDict
from fastapi.responses import Response
from typing import Literal
from . import editing,library,retrieval,explore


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
    minimum_rating:int=Field(0,ge=0,le=5)
    minimum_seconds:int=Field(0,ge=0,le=86400)
    limit:int=Field(10,ge=1,le=50)
    seconds:int=Field(4,ge=1,le=60)
    vertical:bool=False
    variety:bool=True
    suitability:list[Literal["Excellent","Good","Trackable","Partial","Poor","Unknown"]]=Field(default_factory=list,max_length=6)
    offset:int=Field(0,ge=0)
    revision:str=""


class Inventory(Query):
    title:str="Project inventory"
    include_rejected:bool=False
    kind:Literal["","Photo","Video"]=""


class Batch(BaseModel):
    model_config=ConfigDict(extra="forbid")
    ids:list[str]=Field(min_length=1,max_length=25)
    portrait:bool=False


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

    def pool(q,items=None):
        return retrieval.filters(retrieval.load(work) if items is None else items,camera=q.camera,location=q.location,
            animal=q.animal,orientation=q.orientation,minimum_seconds=q.minimum_seconds,minimum_rating=q.minimum_rating,
            favorites=q.favorites,collection=q.collection,talking_head=q.talking_head,
            suitability=q.suitability,rejected=getattr(q,"include_rejected",False))

    def catalog_items(q):
        items=pool(q)
        if q.kind:
            items=[a for a in items if a["kind"]==q.kind]
        if q.query:
            items=retrieval.search(work,items,q.query)
        rows=explore.ordered(items)
        if q.revision and explore.revision(rows)!=q.revision:
            raise HTTPException(409,"Catalog membership changed. Restart pagination.")
        return rows

    @app.post("/v1/overview")
    def overview(q:Inventory):
        return explore.overview(catalog_items(q))

    @app.post("/v1/catalog")
    def catalog_page(q:Inventory):
        return explore.page(catalog_items(q),q.offset,q.limit)

    @app.post("/v1/inventory")
    def project_inventory(q:Inventory):
        return explore.inventory(catalog_items(q),q.title)

    @app.post("/v1/batch")
    def batch(q:Batch):
        items,missing=explore.batch(retrieval.load(work),q.ids)
        return {"items":[explore.detail(a) for a in items],"missing":missing}

    @app.post("/v1/contact-sheet")
    def sheet(q:Batch):
        items,missing=explore.batch(retrieval.load(work),q.ids)
        if missing:
            raise HTTPException(404,"Unknown assets in sheet")
        return Response(content=explore.sheet(work,items,portrait=q.portrait),media_type="image/jpeg")

    @app.post("/v1/similar/{digest}")
    def alternatives(digest:str,q:Query):
        items=retrieval.load(work)
        seed=next((a for a in items if a["sha256"]==digest),None)
        if not seed:
            raise HTTPException(404,"Unknown asset")
        rows=explore.similar(work,seed,pool(q,items),q.limit)
        return {"items":[dict(explore.compact(a),similarity=score) for score,a in rows]}

    @app.get("/v1/projects")
    def project_list():
        from . import projects
        return {"items":[dict(id=key,**{k:row[k] for k in ("name","kind","updated","archived")})
                         for key,row in projects.directory().items()]}

    @app.get("/v1/projects/{pid}")
    def project_context(pid:str):
        from . import projects
        if pid not in projects.directory():
            raise HTTPException(404,"Unknown project")
        try:
            return projects.context(pid,retrieval.load(work))
        except (OSError,ValueError,KeyError):
            raise HTTPException(409,"Project unavailable")

    @app.get("/v1/health")
    def health():
        return {"version":1,"read_only":True}

    @app.post("/v1/search")
    def search(q:Query):
        hits=retrieval.search(work,pool(q),q.query)
        return {"version":1,"count":len(hits),"items":[retrieval.record(a) for a in hits[q.offset:q.offset+q.limit]]}

    @app.post("/v1/shots")
    def shots(q:Query):
        items,brief=retrieval.parse(pool(q),q.query)
        return editing.manifest(editing.shortlist(work,items,brief,q.seconds,q.limit,q.vertical,q.variety))

    @app.get("/v1/assets/{digest}")
    def asset(digest:str):
        for a in retrieval.load(work):
            if a["sha256"]==digest:
                return explore.detail(a)
        raise HTTPException(404,"Unknown asset")
    return app


if __name__=="__main__":
    import uvicorn
    uvicorn.run(create(library.workspace(),os.environ.get("MIE_API_TOKEN","")),
                host="127.0.0.1",port=8765,access_log=False,proxy_headers=False)
