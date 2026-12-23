import scratchattach as sa
import json

targetUsername = "scarfyBlewington"
targetContains = ("scarfy", "blew", "iton","inton","scarf","biew","arfy","wington","ingtom","blewton","bington","curlington","lington","sington","maki","enemy","poppi","scarfi","iborun","lolly","tington","tinglington","Newe","Chwe","Blwe","tuge","Kington","inkington","rington","boyton","girlton","redington","yellowington","ingtion","igton","ingto","tinkerton","lton","kton","mton","inglyton","jington","sadi","lorpington","laprington","cington")

# Note: Scratch session IDs expire frequently. Make sure this token is still valid!
session = sa.Session(".eJxVjz1vwyAURf8Lc-qCwYCztVLUoVGHfgzpYmH8bNPYEBuiqK363_uQsmRAQvdcHbi_5Bxh9WYGsiW7YfjG4_yQgicb0phzGptcaFyHnAldKc6VRNYa7wHD3kwRNiRBTDaEo8ueS1iPyG4ErbFH8NmSM_DJWZNc8MUVxOIVTtM1fLyW0Rvwkp9mfdl1dS-groWRVrfaMi4k15T3FOj2Y3727_vqaVwWuYDi8pO_Rd-K_e6Amingqjt3yiZKC64KRquCVSWyaFeT7Agr2ab1jFu6L-OH0CQ3w0_wedDDDCt-7f4FLs0Bx91OG00csWQ5dMZKK1sFUAuhdVcKplgtFSst55YqTVXdk79_u8V4rw:1wr0qC:_vsnS0CarPbQdgWCqokBut1__qs")

containsAllowed = True
collected_users = set()  # Using a set to avoid duplicate entries automatically

def fetch_followers_recursive(username, current_layer=1, max_layers=2):
    """
    Recursively fetches followers up to a specified layer depth.
    """
    if current_layer > max_layers:
        return

    print(f"\n--- Fetching followers for {username} (Layer {current_layer}/{max_layers}) ---")
    
    try:
        # Connect to the specific user for this layer
        user_obj = session.connect_user(username)
        follows_count = user_obj.follower_count()
        
        # If they have no followers, we can skip
        if follows_count == 0:
            return
            
        followers = user_obj.followers(limit=follows_count)
    except Exception as e:
        print(f"Error fetching data for {username}: {e}")
        return

    for follower in followers:
        f_username = follower.username
        
        # Apply your string filtering logic
        if containsAllowed:
            if any(x in f_username for x in targetContains):
                if f_username not in collected_users:
                    print(f"[Match] {f_username}")
                    collected_users.add(f_username)
                    # Trigger next recursive depth for this valid match
                    fetch_followers_recursive(f_username, current_layer + 1, max_layers)
        else:
            if f_username not in collected_users:
                print(f"[Added] {f_username}")
                collected_users.add(f_username)
                # Trigger next recursive depth for this user
                fetch_followers_recursive(f_username, current_layer + 1, max_layers)

# Start the process with the base target user
# Default max_layers is 2 (Layer 1: target's followers -> Layer 2: those followers' followers)
fetch_followers_recursive(targetUsername, current_layer=1, max_layers=5)

# Convert set back to list for JSON dumping
with open("scarfs.json", "w") as f:
    json.dump(list(collected_users), f, indent=4)

print(f"\nDone! Saved {len(collected_users)} total unique users to scarfs.json.")
