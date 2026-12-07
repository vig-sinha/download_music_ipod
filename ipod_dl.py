#!/usr/bin/env python3
"""
ipod_dl.py - download YouTube / YouTube Music audio, tagged and organized for an iPod.

Single songs  -> Music/<Artist>/Singles/<Title>.m4a
Albums        -> Music/<Album Artist>/<Album>/<01> - <Title>.m4a
                 (with album, artist, track number and square cover art embedded)

Usage:
  python ipod_dl.py URL [URL ...]          # download one or more links
  python ipod_dl.py -f links.txt           # download every link in a text file
  python ipod_dl.py                        # paste links interactively
Options:
  -o DIR      output folder (default: ./Music)
  --mp3       save as MP3 instead of AAC/.m4a
  --no-archive  re-download things you've already downloaded

Album links: use the album's *playlist* link, e.g. on YouTube Music open the album,
then Share -> Copy link (https://music.youtube.com/playlist?list=OLAK5uy_...).
Any normal YouTube playlist also works and is treated as an album.
"""
import argparse
import shutil
import sys
from pathlib import Path

try:
    import yt_dlp
    from yt_dlp.postprocessor.metadataparser import MetadataParserPP
except ImportError:
    sys.exit("yt-dlp isn't installed. Run:  pip install -r requirements.txt")

Actions = MetadataParserPP.Actions

# ffmpeg filter that crops YouTube's 16:9 thumbnails to a square for cover art
SQUARE_CROP = "crop='if(gt(ih,iw),iw,ih)':'if(gt(iw,ih),ih,iw)'"


def metadata_actions(album_mode: bool):
    """Rules that tidy up tags before downloading."""
    actions = [
        # YouTube Music auto-channels are named "Artist - Topic"
        (Actions.REPLACE, "uploader", r" - Topic$", ""),
        # use the real artist if YouTube provides one, else the channel name
        (Actions.INTERPRET, "%(artist,uploader)s", "%(artist)s"),
    ]
    if album_mode:
        actions += [
            # YouTube Music album playlists are titled "Album - <name>"
            (Actions.REPLACE, "playlist_title", r"^Album - ", ""),
            (Actions.INTERPRET, "%(album,playlist_title)s", "%(album)s"),
            (Actions.INTERPRET, "%(track_number,playlist_index)s", "%(track_number)s"),
            # one album artist for every track, so the iPod doesn't split the album
            (Actions.INTERPRET, "%(playlist_uploader,artist)s", "%(album_artist)s"),
            (Actions.REPLACE, "album_artist", r" - Topic$", ""),
        ]
    return actions


def build_opts(out_dir: Path, fmt: str, archive: Path | None, album_mode: bool):
    if album_mode:
        template = "%(album_artist)s/%(album)s/%(playlist_index)02d - %(title)s.%(ext)s"
    else:
        template = "%(artist)s/Singles/%(title)s.%(ext)s"

    opts = {
        "format": "bestaudio[ext=m4a]/bestaudio/best" if fmt == "m4a" else "bestaudio/best",
        "outtmpl": str(out_dir / template),
        "windowsfilenames": True,      # safe names on every OS
        "noplaylist": not album_mode,  # a watch?v=...&list=... link = just that song
        "ignoreerrors": True,          # one unavailable track won't kill an album
        "writethumbnail": True,
        "quiet": False,
        "postprocessors": [
            {"key": "MetadataParser", "when": "pre_process",
             "actions": metadata_actions(album_mode)},
            {"key": "FFmpegThumbnailsConvertor", "format": "jpg", "when": "before_dl"},
            {"key": "FFmpegExtractAudio", "preferredcodec": fmt,
             **({"preferredquality": "0"} if fmt == "mp3" else {})},
            {"key": "FFmpegMetadata", "add_metadata": True},
            {"key": "EmbedThumbnail"},
        ],
        "postprocessor_args": {
            "thumbnailsconvertor+ffmpeg_o": ["-c:v", "mjpeg", "-vf", SQUARE_CROP],
        },
    }
    if archive:
        opts["download_archive"] = str(archive)  # skips anything already downloaded
    return opts


def is_playlist(url: str) -> bool:
    """Ask yt-dlp (without downloading) whether the link is a playlist/album."""
    with yt_dlp.YoutubeDL({"quiet": True, "extract_flat": True, "noplaylist": True}) as ydl:
        try:
            info = ydl.extract_info(url, download=False, process=False)
        except yt_dlp.utils.DownloadError as e:
            print(f"  ! couldn't read {url}: {e}")
            return False
    return (info or {}).get("_type") in ("playlist", "multi_video")


def download(url: str, out_dir: Path, fmt: str, archive: Path | None):
    album = is_playlist(url)
    print(f"\n=== {'ALBUM' if album else 'SONG'}: {url}")
    with yt_dlp.YoutubeDL(build_opts(out_dir, fmt, archive, album)) as ydl:
        return ydl.download([url])


def read_links(args) -> list[str]:
    links = list(args.urls)
    if args.file:
        for line in Path(args.file).read_text(encoding="utf-8").splitlines():
            line = line.strip()
            if line and not line.startswith("#"):
                links.append(line)
    if not links:
        print("Paste links one per line. Press Enter on an empty line to start.")
        while True:
            try:
                line = input("> ").strip()
            except EOFError:
                break
            if not line:
                break
            links.append(line)
    return links


def main():
    p = argparse.ArgumentParser(description="Download YouTube audio for an iPod.")
    p.add_argument("urls", nargs="*", help="song, playlist or album links")
    p.add_argument("-f", "--file", help="text file with one link per line")
    p.add_argument("-o", "--output", default="Music", help="output folder (default: Music)")
    p.add_argument("--mp3", action="store_true", help="save MP3 instead of AAC (.m4a)")
    p.add_argument("--no-archive", action="store_true", help="don't skip previous downloads")
    args = p.parse_args()

    if not shutil.which("ffmpeg"):
        sys.exit("ffmpeg wasn't found. Install it and make sure it's on your PATH.")

    links = read_links(args)
    if not links:
        sys.exit("No links given.")

    out_dir = Path(args.output).expanduser().resolve()
    out_dir.mkdir(parents=True, exist_ok=True)
    archive = None if args.no_archive else out_dir / ".downloaded.txt"
    fmt = "mp3" if args.mp3 else "m4a"

    failures = [u for u in links if download(u, out_dir, fmt, archive) != 0]

    print(f"\nDone. Files are in: {out_dir}")
    if failures:
        print("These links had problems (some tracks may be missing):")
        for u in failures:
            print("  -", u)


if __name__ == "__main__":
    main()
