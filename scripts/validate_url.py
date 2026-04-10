import asyncio
import random
import httpx
import pandas as pd
from fake_useragent import UserAgent

# Initialize UserAgent as a global or inside the function
try:
    ua = UserAgent()
except Exception:
    ua = type('UA', (), {'random': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36'})

async def check_url(client, semaphore, row_tuple, timeout=30):
    """
    Asynchronously checks a single farm URL status.
    Takes a namedtuple from df.itertuples() for efficiency.
    """
    farm_dict = row_tuple._asdict()
    # Remove pandas index if present to keep the dict clean
    if 'Index' in farm_dict:
        del farm_dict['Index']
    
    url = farm_dict.get('website') or farm_dict.get('url') or farm_dict.get('Link')
    
    if not url or pd.isna(url):
        return {**farm_dict, 'website_status': 'Missing URL'}

    if not url.startswith(('http://', 'https://')):
        url = f'http://{url}'

    async with semaphore:
        await asyncio.sleep(random.uniform(1, 4))
        headers = {'User-Agent': ua.random}
        try:
            # Step 1: Attempt HEAD request for speed
            response = await client.head(url, headers=headers, timeout=timeout, follow_redirects=True)
            
            # Step 2: Fallback to GET if HEAD is not supported (common in small servers)
            if response.status_code >= 400:
                response = await client.get(url, headers=headers, timeout=timeout, follow_redirects=True)
            
            status = str(response.status_code)
        except httpx.ConnectTimeout: status = 'Timeout'
        except httpx.ConnectError: status = 'DNS_Error'
        except httpx.ReadTimeout: status = 'Read_Timeout'
        except Exception as e: status = f'Error: {type(e).__name__}'
        
        return {**farm_dict, 'website_status': status}