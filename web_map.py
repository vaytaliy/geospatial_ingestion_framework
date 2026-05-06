import asyncio
import aiohttp
import math
from datetime import datetime
from config_manager import Config, Secrets

# --- CONFIG ---
ACCESS_TOKEN = 'YOUR_MAPILLARY_TOKEN'
LAT, LON = 52.5200, 13.4050  # Example coordinates
RADIUS = 500                 # Meters
# Mapillary uses capture date for temporal filtering
SINCE_DATE = "2025-01-01T00:00:00Z" 

def get_bbox(lat, lon, radius_m):
    R = 6378137 # Earth's radius
    d_lat = radius_m / R
    d_lon = radius_m / (R * math.cos(math.pi * lat / 180))
    
    return [
        lon - d_lon * 180 / math.pi,
        lat - d_lat * 180 / math.pi,
        lon + d_lon * 180 / math.pi,
        lat + d_lat * 180 / math.pi
    ]


async def get_fresh_image_url(image_id, access_token):
    # You must explicitly request the fields you want back
    fields = "id,thumb_original_url,captured_at,geometry"
    url = f"https://graph.mapillary.com/{image_id}"
    
    params = {
        "access_token": access_token,
        "fields": fields
    }

    async with aiohttp.ClientSession() as session:
        async with session.get(url, params=params) as response:
            if response.status == 200:
                data = await response.json()
                # This URL is now 'fresh' and will work for the next few hours
                return data.get('thumb_original_url')
            else:
                print(f"Error: {response.status}")
                return None

async def fetch_metadata():
    bbox = get_bbox(LAT, LON, RADIUS)
    bbox_str = ",".join(map(str, bbox))
    
    # Defining the specific fields you need
    fields = "id,captured_at,is_pano,width,height,geometry"
    
    url = f"https://graph.mapillary.com/images"
    params = {
        "access_token": ACCESS_TOKEN,
        "bbox": bbox_str,
        "start_captured_at": SINCE_DATE,
        "fields": fields,
        "limit": 50
    }

    async with aiohttp.ClientSession() as session:
        try:
            async with session.get(url, params=params) as response:
                if response.status != 200:
                    error_text = await response.text()
                    print(f"Error {response.status}: {error_text}")
                    return

                data = await response.json()
                images = data.get('data', [])

                print(f"--- Found {len(images)} images ---\n")

                for img in images:
                    # 1. Image Name (ID)
                    img_id = img.get('id')
                    
                    # 2. Image Date (Converted from ms timestamp)
                    ms_timestamp = img.get('captured_at')
                    img_date = datetime.fromtimestamp(ms_timestamp / 1000).strftime('%Y-%m-%d %H:%M:%S')
                    
                    # 3. Image Type
                    img_type = "360 (Panorama)" if img.get('is_pano') else "Normal"
                    
                    # 4. Image Resolution
                    res = f"{img.get('width')}x{img.get('height')}"
                    
                    # 5. Latitude & Longitude (Mapillary returns [Lon, Lat])
                    lon_val, lat_val = img.get('geometry', {}).get('coordinates', [None, None])

                    print(f"ID: {img_id}")
                    print(f"  Captured: {img_date}")
                    print(f"  Type:     {img_type}")
                    print(f"  Res:      {res}")
                    print(f"  Coords:   {lat_val}, {lon_val}")
                    print("-" * 30)

        except Exception as e:
            print(f"An error occurred: {e}")

if __name__ == "__main__":
    conf = Config().from_local_file("config.json")
    lat = 51.74982940939919
    long = 11.970796916149018
    radius = 1000

    conf = Config().from_local_file('config.json')
    sec = Secrets().from_local_file('.env')

    mapillary_config = conf.get_part("mapillary")
    at = mapillary_config.get_part("auth", "access_token").get_value()
    # print(res)
    # asyncio.run(fetch_metadata())