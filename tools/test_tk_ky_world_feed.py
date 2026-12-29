import datetime as dt
from tk_ky_world_feed import build

def row(n,title=None,artist="artist",**kw):
    return dict(provider="KY",number=str(n),title=title or str(n),artist=artist,**kw)

today=dt.date(2026,12,29)
latest=dict(schema=1,provider="KY",status="ok",lastSuccess="2026-12-29T00:00:00+09:00",
            metadata=[row(500,releaseDate="2027-02")],
            detected=[row(500,addedDate=str(today))])
top=dict(provider="KY",genreCode="all",date=str(today),songs=[row(i,rank=i) for i in range(1,101)])
known={str(i) for i in range(1,100)}
out=build(latest,{},today,[top],known)
assert out["additionalNumberCount"]==2
assert out["chartOnlyCount"]==1
assert {x["number"] for x in out["metadata"]}=={"100","500"}
assert [x["number"] for x in out["songs"]]==["500"]
assert all("videoUrl" not in x and "videoId" not in x for x in out["metadata"])
assert build(latest,{},today,[],known,out)["additionalNumberCount"]==2
wrong=dict(top,provider="TJ")
assert build(latest,{},today,[wrong],known)["additionalNumberCount"]==1
bad=dict(top,songs=top["songs"][:-1])
assert build(latest,{},today,[bad],known)["additionalNumberCount"]==1
conflict=dict(top,genreCode="01",songs=top["songs"][:-1]+[row(100,title="different",rank=100)])
assert build(latest,{},today,[top,conflict],known)["additionalNumberCount"]==1
print("KY additive metadata regression tests passed")
