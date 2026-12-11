from capturesound.downloader import TagPP, find_youtube_urls, is_playlist_url


def test_find_urls():
    text = "check https://youtu.be/abc123 and https://www.youtube.com/playlist?list=PL1, thanks"
    assert find_youtube_urls(text) == [
        "https://youtu.be/abc123",
        "https://www.youtube.com/playlist?list=PL1",
    ]
    assert find_youtube_urls("no link here") == []


def test_playlist_detection():
    assert is_playlist_url("https://www.youtube.com/playlist?list=PL1")
    assert is_playlist_url("https://music.youtube.com/playlist?list=OLAK5uy_x")
    assert not is_playlist_url("https://www.youtube.com/watch?v=abc&list=PL1")
    assert not is_playlist_url("https://youtu.be/abc?list=PL1")
    assert not is_playlist_url("https://www.youtube.com/watch?v=abc")


def _tag(info):
    return TagPP().run(dict(info))[1]


def test_tags_from_title_split():
    out = _tag({"title": "Daft Punk - Around the World (Official Video)", "uploader": "DaftPunkVEVO"})
    assert (out["artist"], out["track"]) == ("Daft Punk", "Around the World")
    assert out["cs_folder"] == "Singles"


def test_tags_prefer_youtube_music_fields():
    out = _tag({"title": "Whatever", "artists": ["A", "B"], "track": "Song", "album": "LP",
                "playlist_id": "PL1", "playlist_title": "Mix", "playlist_index": 4})
    assert (out["artist"], out["track"], out["album"]) == ("A, B", "Song", "LP")
    assert out["track_number"] == 4
    assert out["cs_folder"] == "Mix"


def test_tags_fallback_to_channel():
    out = _tag({"title": "Song name", "uploader": "Some Artist - Topic"})
    assert (out["artist"], out["track"]) == ("Some Artist", "Song name")
