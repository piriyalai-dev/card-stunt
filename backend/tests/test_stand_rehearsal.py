from core.stand.rehearsal import Equipment, Sheet, resolve


def test_song_publication_and_seat_swap(client, designer, student):
    base = "/api/v1/stand"
    head = {"Authorization": "Bearer " + designer["token"]}
    child = {"Authorization": "Bearer " + student["token"]}
    project = client.post(base+"/projects",headers=head,json={"name":"Rehearsal","slug":"review-test"}).json()
    path = base+"/projects/"+str(project["id"])
    layout = client.post(path+"/layouts",headers=head,json={"name":"Main","rows":1,"cols":2}).json()
    root = base+"/layouts/"+str(layout["id"])
    def put(url, body):
        res = client.put(root+url, headers=head, json=body)
        assert res.status_code == 200, res.text
        return res.json()
    kit = {"items":{"plate":{"kind":"สองหน้า","states":{"front":"red","back":"white"}}},
           "seats":{"0,0":[{"item":"plate","hand":"ขวา"}]}}
    put("/equipment", {"version":1,"equipment":kit})
    move = {"item":"plate","state":"front","hand":"ขวา","action":"flip"}
    cues = [dict(signal="left",beats=8,moves={"0,0":[move]},targets={"0,0":"red"}),
            dict(signal="right",beats=8,moves={"0,1":[dict(hand="ซ้าย",action="point")]}),
            dict(signal="both",beats=8)]
    sheet = dict(title="Green",lyrics=["chant"],cues=cues)
    saved = put("/songs/0",{"sheet":sheet})
    song = "/songs/"+str(saved["id"])
    assert saved["issues"] == []
    assert client.post(root+song+"/publish?version=1",headers=head).status_code == 200
    put("/assignment",dict(code=student["student_code"],name="Student",seat="0,0"))
    put("/assignment",dict(code="other",name="Second",seat="0,1"))
    assert client.patch(path,headers=head,json={"lifecycle":"rehearsal"}).status_code==200
    viewer = base+"/review/review-test/"+str(saved["id"])
    assert client.get(viewer+"?overview=true",headers=child).status_code==403
    response=client.get(viewer,headers=child)
    assert response.status_code==200,response.text
    assert response.json()["cues"][1]["moves"]==[]
    assert "targets" not in response.text and "point" not in response.text
    sheet["title"]="Edited"
    put(song,{"sheet":sheet,"version":1})
    assert client.get(viewer,headers=child).json()["title"]=="Green"
    put("/assignment",dict(code=student["student_code"],name="Student",seat="0,1"))
    assert client.get(viewer,headers=child).json()["cues"][1]["moves"][0]["action"]=="point"
    put(song+"/overview?enabled=true",{})
    overview_data = client.get(viewer+"?overview=true",headers=child).json()
    assert "frames" in overview_data and overview_data["my_seat"] == "0,1"
    # student cannot toggle overview access
    assert client.put(root+song+"/overview?enabled=false",headers=child,json={}).status_code == 403
    put(song+"/overview?enabled=false",{})
    assert client.get(viewer+"?overview=true",headers=child).status_code==403

    # dashboard flags unpublished changes after editing published song
    dash = client.get(root+"/rehearsal", headers=head).json()
    assert dash["songs"][0]["has_unpublished_changes"] is True

    # swap seats via /swap-seats & unassign
    swap_res = client.post(root+"/swap-seats", headers=head, json={"seat_a": "0,0", "seat_b": "0,1", "reason": "test"})
    assert swap_res.status_code == 200 and swap_res.json()["swapped"] is True
    assert client.get(viewer, headers=child).json()["cues"][0]["moves"][0]["action"] == "flip"
    unassign_res = client.delete(root+"/assignment?seat=0,0", headers=head)
    assert unassign_res.status_code == 200 and unassign_res.json()["unassigned"] is True


def test_impossible_target_keeps_draft():
    sheet = Sheet(title="Test",cues=[dict(signal="Drum",beats=4,targets={"0,0":"red"})])
    _, issues = resolve(sheet,Equipment(),{"0,0"})
    assert issues


def test_green_import_preview_commit_and_retry(client, designer):
    base = "/api/v1/stand"
    headers = {"Authorization": "Bearer " + designer["token"]}
    def post(path, body):
        res = client.post(base+path, json=body, headers=headers)
        assert res.status_code in (200,201), res.text
        return res.json()
    project = post("/projects", {"name":"Green"})
    layout = post(f"/projects/{project['id']}/layouts", {"name":"Green","rows":10,"cols":15})
    path = f"/layouts/{layout['id']}/import-green"
    files = dict(songs="song_id,show_code,title,bpm,default_beats\n1,2,Green,120,8",
                 lyrics="song_id,line_no,text\n1,1,chant",
                 frames="song_id,frame_no,cue,name,lyric_line,lyric_highlight,beats\n1,1,left,left,1,chant,8",
                 grids="song_id,frame_no,row_no,"+",".join("ABCDEFGHIJKLMNO")+"\n"+
                 "\n".join(f"1,1,{r},"+",".join(["3"]*15) for r in range(1,11)))
    assert post(path, files)["new_songs"] == 1
    assert post(path+"?commit=true", files)["new_songs"] == 1
    assert post(path+"?commit=true", files)["new_songs"] == 0
    songs=client.get(base+f"/layouts/{layout['id']}/rehearsal",headers=headers).json()["songs"]
    assert len(songs)==1
    res=client.post(base+f"/layouts/{layout['id']}/songs/{songs[0]['id']}/publish?version=1",headers=headers)
    assert res.status_code == 422


def test_independent_plate_faces():
    kit = Equipment.model_validate({"items":{"plate":{"kind":"สองหน้า","states":{"front":"red","back":"white"}}},
          "seats":{"0,0":[{"hand":h,"item":"plate"} for h in ["ซ้าย","ขวา"]]}})
    moves = [dict(action="ยก",hand=h,item="plate",state=s) for h,s in [("ขวา","back"),("ซ้าย","front")]]
    sheet = Sheet(title="Two hands",cues=[dict(signal="ขึ้น",beats=4,moves={"0,0":moves}),
                                        dict(signal="ค้าง",beats=4)])
    frames, issues = resolve(sheet,kit,{"0,0"})
    assert not issues
    assert frames == [{"0,0":"white / red"}]*2


def test_green_bundle_from_directory(client, designer):
    """Optional pilot with authorized local data; no roster copied into fixtures."""
    import os
    from pathlib import Path

    import pytest

    directory = os.getenv("STAND_GREEN_TEST_DATA")
    if not directory:
        pytest.skip("Set STAND_GREEN_TEST_DATA to run the full pilot import")
    files = {name: (Path(directory) / (name + ext)).read_text(encoding="utf-8-sig")
             for name, ext in [("songs",".csv"),("lyrics",".csv"),("frames",".csv"),
                               ("grids",".csv"),("students",".json")]}
    base = "/api/v1/stand"
    headers = {"Authorization": "Bearer " + designer["token"]}
    def post(path, body):
        res = client.post(base+path,json=body,headers=headers)
        assert res.status_code in (200,201), res.text
        return res.json()
    project = post("/projects", {"name":"Green pilot"})
    layout = post(f"/projects/{project['id']}/layouts",{"rows":10,"cols":15,"name":"Green"})
    path = f"/layouts/{layout['id']}"
    pilot = post(path+"/import-green?pilot=true&commit=true", files)
    assert pilot["new_songs"] == 1 and pilot["cues"] >= 3
    for commit, expected in [(False,15),(True,15),(True,0)]:
        report = post(path+"/import-green?commit="+str(commit).lower(), files)
        assert report == dict(songs=16,new_songs=expected,cues=151,seats=150)
    dashboard = client.get(base+path+"/rehearsal",headers=headers).json()
    assert len(dashboard["songs"])==16 and len(dashboard["roster"])==150
    song = next(s for s in dashboard["songs"] if s["title"]=="ขึ้นมือ G")
    cues = client.get(base+path+f"/songs/{song['id']}",headers=headers).json()["sheet"]["cues"]
    assert len(set(c["signal"] for c in cues[:3])) == 3
    assert cues[0]["targets"]==cues[1]["targets"]==cues[2]["targets"]
