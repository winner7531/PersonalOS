from tools import filesystem, system
from tools.spotify import search
from tools.spotify import playback

ALL = filesystem.TOOLS + system.TOOLS + search.TOOLS + playback.TOOLS

TOOL_MAP = {schema["function"]["name"]: func for func, schema in ALL}
TOOLS = [schema for _, schema in ALL]
