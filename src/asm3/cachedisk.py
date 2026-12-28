
"""
Implements a python disk cache in a similar way to memcache,
uses md5sums of the key as filenames.
"""

import asm3.al

import fcntl
import hashlib
import os
import pickle
import re
import stat
import threading
import time

from asm3.sitedefs import DISK_CACHE
from asm3.typehints import Any

def _sanitise_path(path: str) -> str:
    """
    Make sure the path we've been given is safe to use, it should only
    contain letters and numbers
    """
    return re.sub(r'[\W_]+', '', path)

def _is_hex(s: str) -> bool:
    try:
        int(s, 16)
        return True
    except:
        return False

threadlock = threading.Lock()

def _lrunpickle(fname: str) -> None:
    """ Reads a file and returns the unpickled contents, using flock to lock the file """
    with threadlock:
        with open(fname, "rb") as fd:
            fcntl.flock(fd, fcntl.LOCK_EX)
            return pickle.load(fd)

def _lwpickle(fname: str, o: Any) -> None:
    """
    Pickles o to a temporary file, then moves it to fname. This way, nothing can read
    half an entry, and we can replace an entry that was written by another user.
    """
    tmpname = "%s.%s" % (fname, os.urandom(8).hex())
    try:
        with open(tmpname, "xb") as fd:
            pickle.dump(o, fd)
        _match_folder_owner(tmpname)
        os.replace(tmpname, fname)
    finally:
        if os.path.exists(tmpname): os.unlink(tmpname)

def _match_folder_owner(path: str) -> None:
    """
    cron.py is often run as root, while the web application runs as another user.
    If we are root and path belongs to root, give it to the owner of the folder
    that contains it so that the web application can still write to the cache.
    Symlinks and files with more than one hard link are left alone, because they
    can lead to something outside the cache.
    """
    if os.geteuid() != 0: return
    folder = os.stat(os.path.dirname(path)) # follow symlinks, as DISK_CACHE can be one
    st = os.lstat(path)
    if folder.st_uid != 0 and st.st_uid == 0 and (stat.S_ISDIR(st.st_mode) or (stat.S_ISREG(st.st_mode) and st.st_nlink == 1)):
        try:
            os.lchown(path, folder.st_uid, folder.st_gid)
        except OSError as err: # eg: root without CAP_CHOWN in a container, still save the entry
            asm3.al.error("%s: %s" % (path, err), "cachedisk._match_folder_owner")

def _getfilename(key: str, path: str, mkpath: bool = False) -> str:
    """
    Calculates the filename from the key
    (md5 hash)
    If mkpath is True, creates any missing path directories.
    """
    # Is the key already a hash? ie. 32 or 40 chars and hex?
    # If so, don't waste time hashing it again.
    if (len(key) == 32 or len(key) == 40) and _is_hex(key):
        pass
    else:
        m = hashlib.md5()
        if isinstance(key, str): key = key.encode("utf-8") # turn str keys into bytes
        m.update(key)
        key = m.hexdigest()
    if not os.path.exists(DISK_CACHE):
        os.mkdir(DISK_CACHE)
    if path != "":
        path = _sanitise_path(path)
        path = os.path.join(DISK_CACHE, path)
        if mkpath:
            if not os.path.exists(path): os.mkdir(path)
            _match_folder_owner(path)
    else:
        path = DISK_CACHE
    fname = os.path.join(path, key)
    return fname

def delete(key: str, path: str) -> None:
    """
    Removes a value from our disk cache.
    """
    try:
        fname = _getfilename(key, path)
        os.unlink(fname)
    except Exception as err:
        asm3.al.error(str(err), "cachedisk.delete")

def exists(key: str, path: str) -> bool:
    """
    Returns True if a key exists in the cache (does not unpack and check expiry)
    """
    fname = _getfilename(key, path)
    return os.path.exists(fname)

def increment(key: str, path: str, ttl: int) -> int:
    """
    Retrieves a value from our disk cache, increments it and returns the value
    """
    v = get(key, path, int)
    v += 1
    put(key, path, v, ttl)
    return v

def get(key: str, path: str, expectedtype: Any = None) -> Any:
    """
    Retrieves a value from our disk cache. Returns None if the value is not found or has expired.
    expectedtype: A type if one is expected. This was added due to an MD5 collision
    that caused an image to be read as a config dictionary, which wiped out someone's
    config and caused all the database updates to be re-run.
    """
    try:
        fname = _getfilename(key, path)

        # No cache entry found, bail
        if not os.path.exists(fname): return None

        # Pull the entry out
        o = _lrunpickle(fname)

        # Has the entry expired?
        if o["expires"] < time.time():
            delete(key, path)
            return None

        # Is the value of the type we're expecting?
        if expectedtype is not None and not isinstance(o["value"], expectedtype):
            return None

        return o["value"]
    except Exception as err:
        asm3.al.error("%s/%s: %s" % (path, key, err), "cachedisk.get")

def put(key: str, path: str, value: Any, ttl: int) -> None:
    """
    Stores a value in our disk cache with a time to live of ttl. The value
    will be removed if it is accessed past the ttl.
    """
    try:
        fname = _getfilename(key, path, mkpath=True)

        o = {
            "expires": time.time() + ttl,
            "value": value
        }

        # Write the entry
        _lwpickle(fname, o)
    except Exception as err:
        asm3.al.error("%s/%s: %s" % (path, key, err), "cachedisk.put")

def touch(key: str, path: str, newttl: int = 0) -> None:
    """
    Retrieves a value from our disk cache and resets its ttl.
    This can be used to make our timed expiry cache into a sort of hybrid with LRU.
    Returns None if the value is not found or has expired.
    """
    try:
        fname = _getfilename(key, path)

        # No cache entry found, bail
        if not os.path.exists(fname): return None

        # Pull the entry out
        o = _lrunpickle(fname)

        # Has the entry expired?
        now = time.time()
        if o["expires"] < now:
            delete(key, path)
            return None

        # Reset the ttl
        o["expires"] = now + newttl
        _lwpickle(fname, o)

        return o["value"]
    except Exception as err:
        asm3.al.error("%s/%s: %s" % (path, key, err), "cachedisk.touch")

def remove_expired(path: str) -> None:
    """
    Runs through the cache and deletes any files that have expired
    for cache/path
    """
    if DISK_CACHE == "": return
    cache_path = os.path.join(DISK_CACHE, path)
    checked = 0
    removed = 0
    for root, dummy, files in os.walk(cache_path):
        for name in files:
            if name.startswith("."): continue
            checked += 1
            try:
                fpath = os.path.join(root, name)
                o = _lrunpickle(fpath)
                if o["expires"] < time.time():
                    os.unlink(fpath)
                    removed += 1
            except:
                # Move to the next entry if there are problems
                pass
    asm3.al.debug("removed %s expired disk cache entries for '%s' (%s checked)" % (removed, path, checked), "cachedisk.remove_expired")
