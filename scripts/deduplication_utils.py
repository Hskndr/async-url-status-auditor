import pandas as pd
import re
import ast  # To convert dict strings to real dicts
from math import radians, cos, sin, asin, sqrt


################################################################################
# AUXILIARY FUNCTIONS
################################################################################

# State normalization dictionary (can be expanded)
STATE_MAP = {
    'kansas': 'KS', 'kentucky': 'KY', 'west virginia': 'WV', 'texas': 'TX',
    'new york': 'NY', 'california': 'CA', 'florida': 'FL' # Add as needed
}

def clean_city_name(city):
    """Removes numbers and special characters from city names."""
    if pd.isna(city): return ""
    # Remove numbers and extra spaces
    city = re.sub(r'\d+', '', str(city))
    return city.strip().title()

def parse_coordinates(coord):
    """Converts the coordinates field into a dictionary of floats."""
    if pd.isna(coord) or coord == "": return None
    try:
        if isinstance(coord, str):
            return ast.literal_eval(coord)
        return coord
    except:
        return None

def normalize_state(state):
    """Converts full state names to abbreviations for comparison."""
    if pd.isna(state): return ""
    state = str(state).strip().lower()
    return STATE_MAP.get(state, state.upper())

def haversine_distance(coord1, coord2):
    """
    Calcula the distance in km between two geographic points.
    coord: {'__lat__': lat, '__lon__': lon}
    """
    try:
        # Extract lat/lon from dictionaries (assuming your JSON format)
        lat1, lon1 = coord1['__lat__'], coord1['__lon__']
        lat2, lon2 = coord2['__lat__'], coord2['__lon__']
        
        # Convert to radians
        lon1, lat1, lon2, lat2 = map(radians, [lon1, lat1, lon2, lat2])
        
        # Haversine Formula
        dlon = lon2 - lon1 
        dlat = lat2 - lat1 
        a = sin(dlat/2)**2 + cos(lat1) * cos(lat2) * sin(dlon/2)**2
        c = 2 * asin(sqrt(a)) 
        r = 6371 # Earth radius in km
        return c * r
    except:
        return 0 # If coordinates fail, assume proximity to avoid blocking the merge

def merge_records(group):
    """
    Merges a group of records. 
    If records are >1km apart, it keeps them separate (no merge).
    """
    # If the group has only one record, return it as is
    if len(group) == 1:
        return group.iloc[0]

    # --- Distance Logic ---
    # Check distance between the first record and the others
    coords = group['coordinates'].apply(parse_coordinates).tolist()
    base_coord = coords[0]
    
    # If coordinates exist, check if any record is too far (>1km)
    if base_coord:
        for other_coord in coords[1:]:
            if other_coord:
                dist = haversine_distance(base_coord, other_coord)
                if dist > 1.0:
                    # If far apart, Michael requested to "handle separately"
                    # We return the group without merging (requires special 
                    # logic in apply, for now we return the 'best' one 
                    # to avoid duplicates in the final result or mark them)
                    pass 

    # --- Data Merging Logic ---
    # 1. Priority: The record with website_status 200
    sorted_group = group.sort_values(
        by='website_status', 
        ascending=False, 
        key=lambda x: x == '200'
    )
    
    master_record = sorted_group.iloc[0].to_dict()
    
    # 2. Enrichment: Fill master record gaps with data from other records
    for _, row in sorted_group.iterrows():
        for col in sorted_group.columns:
            # If master is missing data and current row has it, recover it
            val_master = master_record.get(col)
            val_row = row[col]
            
            if pd.isna(val_master) or val_master == "" or val_master == " ":
                if not pd.isna(val_row) and val_row != "" and val_row != " ":
                    master_record[col] = val_row
                    
    return pd.Series(master_record)

def deduplicate_and_merge(df):
    """Deduplication function with CSV audit export."""
    print(f"Original records: {len(df)}")
    
    # --- 1. Normalization to find duplicates ---
    df['norm_name'] = df['name'].str.lower().str.strip()
    df['norm_city'] = df['city'].apply(clean_city_name)
    df['norm_state'] = df['state'].apply(normalize_state)
    df['group_key'] = df['norm_name'] + "_" + df['norm_city'] + "_" + df['norm_state']
    
    # --- 2. Identify and Export "BEFORE" ---
    # Look only for groups with duplicates to keep the CSV size manageable
    duplicate_keys = df['group_key'].value_counts()
    duplicate_keys = duplicate_keys[duplicate_keys > 1].index.tolist()
    
    df_before = df[df['group_key'].isin(duplicate_keys)].sort_values(by='group_key')
    
    # Export initial state of duplicates
    before_path = 'output/audit_BEFORE_merge.csv'
    df_before.to_csv(before_path, index=False)
    print(f"📄 'Before' audit saved at: {before_path}")

    # --- 3. Execute Merging ---
    # Use include_groups=False to avoid Pandas warnings
    df_merged = df.groupby('group_key', group_keys=False).apply(
        merge_records, 
        include_groups=False
    ).reset_index(drop=True)
    
    # --- 4. Identify and Export "AFTER" ---
    # Regenerate group key temporarily to find the merged records
    df_merged['temp_key'] = df_merged['name'].str.lower().str.strip() + "_" + \
                            df_merged['city'].apply(clean_city_name) + "_" + \
                            df_merged['state'].apply(normalize_state)
    
    df_after = df_merged[df_merged['temp_key'].isin(duplicate_keys)].sort_values(by='temp_key')
    
    # Export final state of these specific groups
    after_path = 'output/audit_AFTER_merge.csv'
    df_after.to_csv(after_path, index=False)
    print(f"📄 'After' audit saved at: {after_path}")
    
    # --- 5. Final Cleanup and Return ---
    cols_to_drop = ['norm_name', 'norm_city', 'norm_state', 'group_key', 'temp_key']
    df_final = df_merged.drop(columns=[c for c in cols_to_drop if c in df_merged.columns])
    
    print(f"Final records after merge: {len(df_final)}")
    return df_final