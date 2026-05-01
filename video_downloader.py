import yt_dlp
import os
import uuid
import logging

MAX_FILE_SIZE = 50 * 1024 * 1024  # 50 MB in bytes

def get_video_info(url: str):
    ydl_opts = {
        'quiet': True,
        'no_warnings': True,
        'skip_download': True,
    }

    try:
        with yt_dlp.YoutubeDL(ydl_opts) as ydl:
            info = ydl.extract_info(url, download=False)
            
            title = info.get('title', 'Unknown Title')
            thumbnail = info.get('thumbnail', None)
            formats = info.get('formats', [])
            
            available_formats = []
            
            # We filter for formats that have both video and audio, or are audio-only.
            # This avoids needing ffmpeg for merging separate video and audio streams.
            # YouTube pre-merged formats usually go up to 720p.
            seen_resolutions = set()

            for f in formats:
                filesize = f.get('filesize') or f.get('filesize_approx') or 0
                
                # Check 50MB limit. If size is unknown (0), we might still try it, 
                # but it's risky for the 50MB limit. We will allow small unknown formats.
                if filesize > MAX_FILE_SIZE:
                    continue
                
                format_id = f.get('format_id')
                ext = f.get('ext')
                vcodec = f.get('vcodec')
                acodec = f.get('acodec')
                height = f.get('height')
                
                # Video + Audio (pre-merged)
                if vcodec != 'none' and acodec != 'none' and height:
                    res_label = f"{height}p"
                    # Keep only one best format per resolution to avoid clutter
                    if res_label not in seen_resolutions:
                        available_formats.append({
                            'format_id': format_id,
                            'label': f"Видео {res_label}" + (f" (~{filesize // (1024*1024)}MB)" if filesize else ""),
                            'type': 'video'
                        })
                        seen_resolutions.add(res_label)
                
                # Audio only
                elif vcodec == 'none' and acodec != 'none':
                    if 'Audio' not in seen_resolutions:
                        available_formats.append({
                            'format_id': format_id, # or we could use 'bestaudio' later
                            'label': f"Аудио" + (f" (~{filesize // (1024*1024)}MB)" if filesize else ""),
                            'type': 'audio'
                        })
                        seen_resolutions.add('Audio')

            # Re-sort: Audio first, then videos by height ascending (roughly)
            # Actually, just reversing the list often works for yt-dlp as it returns worst to best
            
            return {
                'title': title,
                'thumbnail': thumbnail,
                'formats': available_formats,
                'duration': info.get('duration')
            }

    except Exception as e:
        logging.error(f"Error extracting info for {url}: {e}")
        return None

def download_file(url: str, format_id: str, is_audio: bool = False):
    """
    Downloads the video or audio to a temporary file.
    Returns the path to the downloaded file.
    """
    temp_dir = "temp_downloads"
    os.makedirs(temp_dir, exist_ok=True)
    
    file_id = str(uuid.uuid4())
    # Extension will be determined by yt-dlp, so we use a template
    outtmpl = os.path.join(temp_dir, f"{file_id}.%(ext)s")
    
    ydl_opts = {
        'format': format_id,
        'outtmpl': outtmpl,
        'quiet': True,
        'no_warnings': True,
        # 'max_filesize': MAX_FILE_SIZE, # Can enforce during download too
    }
    
    try:
        with yt_dlp.YoutubeDL(ydl_opts) as ydl:
            info = ydl.extract_info(url, download=True)
            # Find the actual downloaded file path
            filename = ydl.prepare_filename(info)
            if os.path.exists(filename):
                # Check size one last time just to be safe before sending to TG
                if os.path.getsize(filename) > MAX_FILE_SIZE:
                    os.remove(filename)
                    return None
                return filename
            return None
    except Exception as e:
        logging.error(f"Error downloading {url} with format {format_id}: {e}")
        return None
