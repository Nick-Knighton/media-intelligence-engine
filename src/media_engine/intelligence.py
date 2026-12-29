"""Offline visual retrieval and animal-only wildlife suggestions."""
from functools import lru_cache
from io import BytesIO
import json
import os
from pathlib import Path
import tomllib
from . import catalog, library, safety

SIG = "siglip2-75de2d55-v1"
BIO = "bioclip2-2957b322-tol200m-5f2dc493-v3"


def key(a):
    return SIG + ":" + str(a.get("visual", {}).get("sample_id", "thumbnail"))


def species_key(a):
    return BIO + ":" + key(a) + json.dumps(catalog.animals(a))


def runtime():
    settings = tomllib.loads(Path("config.toml").read_text(encoding="utf-8-sig"))
    root = safety.local(Path(settings["vision"]["models"]).parent)
    os.environ.update(HF_HUB_OFFLINE="1", TRANSFORMERS_OFFLINE="1",
                      HF_HOME=str(root/"HF"), TORCH_HOME=str(root/"Torch"))
    import torch
    torch.set_num_threads(2 if os.getenv("MIE_QUIET") else 4)
    return root


@lru_cache(maxsize=1)
def encoder():
    path = runtime()/"SigLIP2"
    from transformers import AutoModel, AutoProcessor
    return (AutoModel.from_pretrained(path, local_files_only=True, use_safetensors=True).eval(),
            AutoProcessor.from_pretrained(path, local_files_only=True, use_fast=False))


def encode(**kwargs):
    model, processor = encoder()
    import torch
    with torch.inference_mode():
        if "text" in kwargs:
            values = processor(text=kwargs["text"], padding="max_length", max_length=64,
                               truncation=True, return_tensors="pt")
            vectors = model.get_text_features(**values)
        else:
            vectors = model.get_image_features(**processor(**kwargs, return_tensors="pt"))
        return torch.nn.functional.normalize(vectors).numpy()


def rank(work, items, query):
    import numpy as np
    text = encode(text=[query.strip().lower()])[0]
    scores = []
    with catalog.connect(work) as db:
        for a in items:
            blob = catalog.cached(db,a,key(a))
            if blob:
                matrix = np.frombuffer(blob,np.float32).reshape(-1,len(text))
                scores.append((float((matrix @ text).max()),a))
    return [a for _,a in sorted(scores,key=lambda pair:-pair[0])]


@lru_cache(maxsize=1)
def wildlife():
    folder = runtime()/"BioCLIP2"
    import open_clip
    import numpy as np
    model, _, transform = open_clip.create_model_and_transforms(
        "ViT-L-14", pretrained=str(folder/"open_clip_model.safetensors"))
    refs = np.load(folder/"txt_emb_species.npy", mmap_mode="r", allow_pickle=False)
    labels = json.loads((folder/"txt_emb_species.json").read_text(encoding="utf8"))
    if refs.shape != (768,len(labels)):
        raise ValueError("Species reference mismatch")
    return model.eval(), transform, refs, labels


def compatible(groups,taxonomy):
    if taxonomy[0] != "Animalia" or taxonomy[5] == "Homo":
        return False
    if set(groups) <= {"fish","fishes"}:
        # TreeOfLife omits class on most ray-finned fish. Match known orders too.
        return taxonomy[2] in {"Actinopterygii","Chondrichthyes","Elasmobranchii",
                               "Holocephali","Coelacanthi","Petromyzonti","Myxini"} or (
            taxonomy[1]=="Chordata" and taxonomy[3] in {
                "Perciformes","Cypriniformes","Siluriformes","Characiformes","Scorpaeniformes",
                "Anguilliformes","Pleuronectiformes","Cyprinodontiformes","Gadiformes",
                "Tetraodontiformes","Clupeiformes","Ophidiiformes","Lophiiformes","Stomiiformes",
                "Syngnathiformes","Aulopiformes","Osmeriformes","Atheriniformes","Myctophiformes",
                "Beloniformes","Beryciformes","Osteoglossiformes","Salmoniformes","Gobiesociformes",
                "Gymnotiformes","Mugiliformes","Batrachoidiformes"})
    if all("gorilla" in g for g in groups):
        return taxonomy[5] == "Gorilla"
    if set(groups) <= {"bird","birds"}:
        return taxonomy[2] == "Aves"
    return True


def identify(images,groups):
    model, transform, refs, labels = wildlife()
    import numpy as np
    import torch
    with torch.inference_mode():
        features = model.encode_image(torch.stack([transform(im) for im in images]),normalize=True)
        scores = features.numpy() @ refs
    votes = {}
    for row in scores:
        taxonomy, name = labels[row.argmax()]
        if not compatible(groups,taxonomy):
            continue
        species = " ".join(taxonomy[5:])
        label = f"{name} ({species})" if name else species
        votes[label] = votes.get(label,0)+1
    return dict(frames=len(images), votes=votes)


def analyze(a, images, vectors):
    groups = catalog.animals(a)
    if not groups:
        return None
    prompts = ["a photo of "+group for group in groups]
    negative = ["a photo of people", "a landscape without animals", "a photo of an empty scene",
                "an underwater photo of a diver", "an underwater photo of empty water"]
    scores = vectors @ encode(text=prompts+negative).T
    selected = [im for im,row in zip(images,scores)
                if max(row[:len(groups)]) > max(row[len(groups):])]
    return identify(selected,groups) if selected else dict(frames=0,votes={})


def build(photos_only=False):
    from PIL import Image
    import numpy as np
    work = library.workspace()
    items = library.snapshot(work)[0]
    if photos_only:
        items=[a for a in items if a["kind"]=="Photo"]
    catalog.attach(work,items)
    with catalog.connect(work,True) as db:
        for index,a in enumerate(items):
            from .jobs import checkpoint
            checkpoint(index, len(items))
            blob = catalog.cached(db,a,key(a))
            eligible = bool(catalog.animals(a)) and "species" not in a
            if blob and not eligible:
                continue
            frames = ([f["jpeg"] for f in library.sample_list(work,a["visual"]["sample_id"])]
                      if a.get("visual") else [library.thumbnail(work,a["sha256"])])
            images = [Image.open(BytesIO(data)).convert("RGB") for data in frames if data]
            if not images:
                continue
            if not blob:
                vectors = encode(images=images)
                catalog.store(db,a,key(a),vectors.tobytes())
            else:
                vectors = np.frombuffer(blob,np.float32).reshape(len(images),-1)
            result = analyze(a,images,vectors) if eligible else None
            if result:
                catalog.store(db,a,species_key(a),json.dumps(result))
            print(a["id"], len(images), result or "visual search only", flush=True)


if __name__ == "__main__":
    import argparse
    parser=argparse.ArgumentParser()
    parser.add_argument("--photos-only",action="store_true")
    build(parser.parse_args().photos_only)
