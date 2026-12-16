"""Test only: search subtitles for a video with the agent's own module and save the raw files (not next to the video).
usage: subget.py video outdir langs per_lang"""
import json, os, sys
sys.path.insert(0, "~/.local/share/magneticplayer")
import mp_subs
mp_subs.add_venv_path()

video, out, langs, per = sys.argv[1], sys.argv[2], sys.argv[3].split(","), int(sys.argv[4])
cfg = json.load(open(os.path.expanduser("~/.config/magneticplayer/config.json")))
s = mp_subs.Subtitles(cfg, lambda: None)
res = s.search(video, langs)
os.makedirs(out, exist_ok=True)
sl, _ = mp_subs._subliminal()
_, v, found = s.cache[video]
names, configs = s.providers()
done = {l: 0 for l in langs}
for r in res["results"]:
    if done.get(r["lang"], per) >= per:
        continue
    sub = found[f"{r['provider']}:{r['id']}"]
    try:
        with sl.ProviderPool(providers=names, provider_configs=configs) as pool:
            if r["provider"] == "opensubtitlescom" and "username" not in configs.get("opensubtitlescom", {}):
                s._oscom_anonymous(pool, sub)
            else:
                pool.download_subtitle(sub)
        if not sub.content or mp_subs._broken(sub):
            continue
        text = mp_subs.to_srt(sub.content, video)
    except Exception as e:  # noqa: BLE001
        print("skip", r["provider"], r["id"], type(e).__name__, str(e)[:80])
        continue
    done[r["lang"]] += 1
    name = f"{r['lang']}{done[r['lang']]}{'-hi' if r.get('hi') else ''}.srt"
    with open(os.path.join(out, name), "w", encoding="utf-8") as f:
        f.write(text)
    print(name, r["provider"], r["score"], "hash" if r.get("hash_match") else "", (r.get("release") or "")[:60])
