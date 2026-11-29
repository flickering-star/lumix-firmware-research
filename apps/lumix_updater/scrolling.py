"""Route wheel/trackpad events from a scroll area's child controls."""
import sys
import tkinter as tk


def bind_scrolling(container, view):
    # Tk sends wheel events to the child under the pointer, not its parents.
    # A leading shared tag also prevents a closed combobox changing selection.
    tag='LumixScroll_'+str(container)
    remainder=0.0
    canvas=isinstance(view,tk.Canvas)
    if canvas:view.configure(yscrollincrement=1)

    def wheel(event):
        nonlocal remainder
        if event.state & 1:return
        if canvas:
            bounds=view.bbox('all')
            if not bounds or bounds[3]-bounds[1]<=view.winfo_height():return 'break'
        number=getattr(event,'num',None)
        if number in (4,5):amount=(-40 if number==4 else 40) if canvas else (-3 if number==4 else 3)
        else:
            delta=getattr(event,'delta',0)
            if canvas:amount=-delta*4 if sys.platform=='darwin' else -delta/120*40
            else:amount=-delta if sys.platform=='darwin' else -delta/120*3
        remainder+=amount
        units=int(remainder)
        remainder-=units
        if units:view.yview_scroll(units,'units')
        return 'break'

    for event in ('<MouseWheel>','<Button-4>','<Button-5>'):
        container.bind_class(tag,event,wheel)

    def attach(widget):
        tags=widget.bindtags()
        if tag not in tags:widget.bindtags((tag,)+tags)
        for child in widget.winfo_children():attach(child)
    attach(container)
    return attach
