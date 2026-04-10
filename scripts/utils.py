import aiofiles
import json
import pandas as pd

################################################################################    
# Load data from json Firefoo/Firebase exports and structure it into a DataFrame. 
################################################################################ 
async def load_data_to_dataframe(file_path):
    """
    Specially designed for Firefoo/Firebase exports.
    Extracts nested records from the 'data' key and flattens them into a DataFrame.
    """
    print(f"Loading and structuring data from {file_path}...")
    try:
        async with aiofiles.open(file_path, mode='r', encoding='utf-8-sig', errors='replace') as f:
            content = await f.read()
            # strict=False is necessary for control characters like the ones in "Honeys"
            raw_data = json.loads(content, strict=False)
            
            # Access the 'data' key which contains the farm records
            # Firefoo structure: {"meta": {...}, "data": {"ID1": {farm}, "ID2": {farm}}}
            farms_dict = raw_data.get('data', {})
            
            if not farms_dict:
                print("Warning: No records found in the 'data' key.")
                return None

            # Convert dictionary of dictionaries to DataFrame
            # orient='index' tells pandas that keys ("1337", etc) are rows, not columns
            df = pd.DataFrame.from_dict(farms_dict, orient='index')
            
            # Reset index to move the Firebase ID to a proper column (optional but cleaner)
            df.reset_index(inplace=True)
            df.rename(columns={'index': 'firebase_id'}, inplace=True)

            print(f"Success! Data structured. Shape: {df.shape}")
            return df
            
    except Exception as e:
        print(f"Unexpected error loading Firebase JSON: {e}")
        return None


async def export_duplicates_for_review(df, output_path='output/duplicates_to_review.csv'):
    """
    Identifies and exports duplicate records based on uniqueID and (Name + City) 
    for manual inspection. It groups them together for easier comparison.
    """
    print(f"Analyzing duplicates for manual review...")

    # 1. Identify records with duplicated uniqueID
    # We use keep=False to see ALL instances of the duplicate, not just the second one
    dupes_unique_id = df[df.duplicated(subset=['uniqueID'], keep=False)]

    # 2. Identify potential business duplicates by Name and City
    # We normalize names to lowercase to catch "Farm LLC" vs "farm llc"
    df_temp = df.copy()
    df_temp['name_norm'] = df_temp['name'].str.lower().str.strip()
    df_temp['city_norm'] = df_temp['city'].str.lower().str.strip()
    
    dupes_business = df_temp[df_temp.duplicated(subset=['name_norm', 'city_norm'], keep=False)]

    # 3. Combine both sets and remove internal overlap
    all_suspicious = pd.concat([dupes_unique_id, dupes_business]).drop_duplicates(subset=['firebase_id'])

    if not all_suspicious.empty:
        # Sort by name so duplicates appear together in the CSV
        all_suspicious = all_suspicious.sort_values(by=['name', 'city'])
        
        # Select relevant columns for manual review to avoid horizontal scrolling overload
        review_cols = [
            'name', 'city', 'state', 'uniqueID', 'website', 
            'phone', 'address','coordinates', 'firebase_id',
            'email','firstName','scraped_emails','proof'            
        ]
        # Only include columns that actually exist in the dataframe
        available_review_cols = [c for c in review_cols if c in all_suspicious.columns]
        
        all_suspicious[available_review_cols].to_csv(output_path, index=False)
        print(f"Done! {len(all_suspicious)} records exported to {output_path}")
    else:
        print("No duplicates found to export.")

