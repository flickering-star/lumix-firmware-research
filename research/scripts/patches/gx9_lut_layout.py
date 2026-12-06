"""Read the fixed shared C layout; do not maintain a second address table."""
import re
from pathlib import Path

HEADER=Path('research/gx9_lut_layout.h')
LAYOUT={name:int(value,0) for name,value in re.findall(
 r'^#define GX9_LUT_(\w+) (0x[0-9a-f]+|[0-9]+)u$',HEADER.read_text(),re.M)}
assert LAYOUT['CODE_BYTES']==LAYOUT['CONTEXT_OFFSET']
assert LAYOUT['STOCK_STYLES']+LAYOUT['CELLS']==LAYOUT['MENU_TOTAL']
assert LAYOUT['IO_OFFSET']+LAYOUT['IO_BYTES']==LAYOUT['IMAGE_BYTES']
assert LAYOUT['IMAGE_ADDRESS']+LAYOUT['IMAGE_BYTES']<=0x04773000
