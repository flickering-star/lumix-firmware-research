"""Native themed desktop guide; all USB/download/codec work stays off the UI thread."""
from __future__ import annotations

from datetime import datetime
from pathlib import Path
import queue
import subprocess
import sys
import threading
import tkinter as tk
from tkinter import filedialog,messagebox,ttk
import webbrowser

from . import __version__
from .about import show_help
from .backup import SLEEP_INSTRUCTIONS,copy_flash
from .download import OFFICIAL_PAGE
from .firmware import STOCK_RESTORE_RESET,catalog
from .workflow import Workflow
from .models import model_spec
from .formats import FORMATS
from .scrolling import bind_scrolling
from .selection import feature_definitions,resolve_selection,toggle_feature


class App:
    def __init__(self,root,*,assets=None,workflow=None):
        self.root=root;self.workflow=workflow or Workflow(assets=assets)
        self.assets=assets;self.events=queue.Queue();self.busy=None
        self.backup_cancel=threading.Event();self.backup_folder=None;self.close_after_backup=False
        _,self.catalog=catalog(assets)
        root.title('Lumix Firmware Updater');root.geometry('840x840');root.minsize(800,690)
        root.protocol('WM_DELETE_WINDOW',self.close)
        outer=ttk.Frame(root,padding=22);outer.pack(fill='both',expand=True)
        header=ttk.Frame(outer);header.pack(fill='x')
        ttk.Label(header,text='Lumix Firmware Updater',font=('TkDefaultFont',19,'bold')).pack(side='left')
        self.help_window=None
        ttk.Button(header,text='? Help',command=self.on_help).pack(side='right')
        ttk.Label(outer,text='Prepare an SD update, then install it using the camera.',wraplength=730).pack(anchor='w',pady=(6,18))
        self.tabs=ttk.Notebook(outer);self.tabs.pack(fill='both',expand=True)
        self.pages=[ttk.Frame(self.tabs,padding=18) for _ in range(3)]
        for page,label in zip(self.pages,('1  Camera','2  Firmware','3  Install')):self.tabs.add(page,text=label)
        self.camera_text=tk.StringVar(value='Connect an awake GM1, GM1S, GM5, GX9 or GX7MK3 in service mode, then read its firmware.')
        page=self.pages[0]
        ttk.Label(page,text='Read the connected camera',font=('TkDefaultFont',13,'bold')).pack(anchor='w')
        ttk.Label(page,textvariable=self.camera_text,wraplength=670,justify='left').pack(anchor='w',pady=(12,18))
        self.read_button=ttk.Button(page,text='Read camera',command=self.on_inspect);self.read_button.pack(anchor='w')
        row=ttk.Frame(page);row.pack(fill='x',pady=(12,0))
        ttk.Button(row,text='USB connection help',command=self.connection_help).pack(side='left')
        self.driver_button=None;self.driver_install_button=None
        if sys.platform=='win32':
            self.driver_install_button=ttk.Button(row,text='Install WinUSB',command=self.on_install_driver)
            self.driver_install_button.pack(side='left',padx=(10,0))
            self.driver_button=ttk.Button(row,text='Windows USB driver setup…',command=self.driver_help)
            self.driver_button.pack(side='left',padx=(10,0))
        ttk.Label(page,text='Patching requires a reviewed camera build. GX9/GX7MK3 supports firmware 1.5. Data backup is for GM cameras.',
            wraplength=660).pack(anchor='w',pady=(16,0))
        ttk.Separator(page).pack(fill='x',pady=16)
        ttk.Label(page,text='Data backup — entire 32 MiB',font=('TkDefaultFont',12,'bold')).pack(anchor='w')
        ttk.Label(page,text=SLEEP_INSTRUCTIONS,wraplength=660,justify='left').pack(anchor='w',pady=(8,10))
        self.backup_button=ttk.Button(page,text='Data backup / Resume…',command=self.on_backup)
        self.backup_button.pack(anchor='w')
        page=self.pages[1]
        canvas=tk.Canvas(page,highlightthickness=0,width=1,height=1)
        scroll=ttk.Scrollbar(page,orient='vertical',command=canvas.yview)
        canvas.configure(yscrollcommand=scroll.set);scroll.pack(side='right',fill='y');canvas.pack(fill='both',expand=True)
        page=ttk.Frame(canvas);window=canvas.create_window(0,0,window=page,anchor='nw')
        page.bind('<Configure>',lambda e:canvas.configure(scrollregion=canvas.bbox('all')))
        canvas.bind('<Configure>',lambda e:canvas.itemconfigure(window,width=e.width))
        ttk.Label(page,text='Choose patches',font=('TkDefaultFont',13,'bold')).pack(anchor='w')
        self.choice=tk.StringVar(value='stable')
        self.patch_frame=ttk.Frame(page);self.patch_frame.pack(fill='x')
        self.patch_notice=tk.StringVar()
        self.rebuild_patch_controls()
        ttk.Label(page,textvariable=self.patch_notice,wraplength=620).pack(anchor='w',pady=(12,0))
        ttk.Label(page,text='Required patches are checked automatically. Unchecking a requirement also removes patches that need it. '
            'Leave every patch unchecked to prepare stock restore.',wraplength=620).pack(anchor='w',pady=(6,0))
        self.delivery=tk.StringVar(value='plugin')
        self.delivery_frame=ttk.Frame(page)
        ttk.Label(self.delivery_frame,text='GX9 LUT delivery:').pack(side='left')
        self.delivery_menu=ttk.Combobox(self.delivery_frame,state='readonly',width=34,
            values=('Baked into firmware','SD plugin (recommended)'))
        self.delivery_menu.current(1);self.delivery_menu.pack(side='left',padx=(8,0))
        self.delivery_menu.bind('<<ComboboxSelected>>',lambda e:self.delivery.set(
            'plugin' if self.delivery_menu.current()==1 else 'baked'))
        self.delivery_anchor=ttk.Separator(page);self.delivery_anchor.pack(fill='x',pady=18)
        self.format=tk.StringVar(value='upd');self.format_hint=tk.StringVar(value=FORMATS['upd'][1])
        row=ttk.Frame(page);row.pack(fill='x')
        ttk.Label(row,text='Output format:').pack(side='left')
        self.format_menu=ttk.Combobox(row,state='readonly',values=[FORMATS[k][0] for k in FORMATS],width=47)
        self.format_menu.current(2);self.format_menu.pack(side='left',padx=(8,0))
        self.format_menu.bind('<<ComboboxSelected>>',self.format_changed)
        ttk.Label(page,textvariable=self.format_hint,wraplength=610).pack(anchor='w',pady=(6,12))
        self.source=tk.StringVar(value='backup');self.local=tk.StringVar();self.backup_source=tk.StringVar()
        self.backup_source_button=ttk.Radiobutton(page,text='Use a full GM backup (copy or resume if needed)',
            variable=self.source,value='backup')
        self.backup_source_button.pack(anchor='w')
        row=ttk.Frame(page);row.pack(fill='x',pady=(5,0))
        ttk.Entry(row,textvariable=self.backup_source).pack(side='left',fill='x',expand=True)
        ttk.Button(row,text='Backup folder…',command=self.choose_backup).pack(side='left',padx=(7,0))
        ttk.Label(page,text='A completed backup is verified against this camera and reused. Before copying: '
            'Setup → Economy → Sleep Mode → OFF. A new32MiB copy can take an hour or longer; use the same folder to resume.',
            wraplength=610).pack(anchor='w',pady=(6,12))
        self.download_text=tk.StringVar(value='Download the official firmware for the detected camera')
        self.download_button=ttk.Radiobutton(page,textvariable=self.download_text,variable=self.source,value='download',
            command=self.source_changed);self.download_button.pack(anchor='w')
        row=ttk.Frame(page);row.pack(fill='x',pady=(8,0))
        self.local_button=ttk.Radiobutton(row,text='Use an official BIN or ZIP:',variable=self.source,value='local',
            command=self.source_changed);self.local_button.pack(side='left')
        ttk.Entry(row,textvariable=self.local).pack(side='left',fill='x',expand=True,padx=7)
        self.local_choose=ttk.Button(row,text='Choose file…',command=self.choose_file);self.local_choose.pack(side='left')
        ttk.Label(page,text='Every reconstructed component is verified before saving. AHX requires a full same-body backup. '
            'GM1S always uses a backup and does not receive a language unlock.',wraplength=610).pack(anchor='w',pady=(12,0))
        self.build_button=ttk.Button(page,text='Prepare update and stock restore…',command=self.on_prepare,state='disabled')
        self.build_button.pack(anchor='w',pady=(18,0))
        self.attach_firmware_scroll=bind_scrolling(self.pages[1],canvas)
        page=self.pages[2]
        instructions=ttk.Frame(page);instructions.pack(fill='both',expand=True)
        self.steps=tk.Text(instructions,width=1,height=9,wrap='word',relief='flat',font=('TkDefaultFont',11))
        steps_scroll=ttk.Scrollbar(instructions,orient='vertical',command=self.steps.yview)
        self.steps.configure(yscrollcommand=steps_scroll.set)
        steps_scroll.pack(side='right',fill='y');self.steps.pack(side='left',fill='both',expand=True)
        self.set_steps('Prepare the firmware files first. The camera performs installation from its SD card.')
        bind_scrolling(instructions,self.steps)
        row=ttk.Frame(page);row.pack(fill='x',pady=(12,6))
        self.open_button=ttk.Button(row,text='Open prepared folder',command=self.open_folder,state='disabled');self.open_button.pack(side='left')
        self.card=tk.BooleanVar(value=False)
        self.card_check=ttk.Checkbutton(page,text='I copied the update and inserted the card with the camera switched off.',variable=self.card)
        self.card_check.pack(anchor='w',pady=(8,4))
        self.enable_button=ttk.Button(page,text='Enable this update',command=self.on_enable,state='disabled');self.enable_button.pack(anchor='w',pady=(5,0))
        limits=ttk.Frame(page);limits.pack(fill='x',pady=(14,0))
        self.limitations=tk.Text(limits,width=1,height=4,wrap='word',relief='flat',font=('TkDefaultFont',10))
        limits_scroll=ttk.Scrollbar(limits,orient='vertical',command=self.limitations.yview)
        self.limitations.configure(yscrollcommand=limits_scroll.set)
        limits_scroll.pack(side='right',fill='y');self.limitations.pack(side='left',fill='x',expand=True)
        self.set_limitations([])
        bind_scrolling(limits,self.limitations)
        self.status=tk.StringVar(value='Ready')
        self.bar=ttk.Progressbar(outer,mode='determinate');self.bar.pack(fill='x',pady=(15,6))
        ttk.Label(outer,textvariable=self.status,wraplength=730).pack(anchor='w')
        footer=ttk.Frame(outer);footer.pack(fill='x')
        ttk.Label(footer,text='Version '+__version__,font=('TkDefaultFont',9)).pack(side='right')
        root.after(80,self.poll)

    def on_help(self):
        if self.help_window is not None and self.help_window.winfo_exists():
            self.help_window.lift();return
        self.help_window=show_help(self.root)

    def rebuild_patch_controls(self):
        for child in self.patch_frame.winfo_children():child.destroy()
        self.patch_requested={'stable'};self.patch_vars={};self.choice_buttons=[]
        for key,item in feature_definitions(self.catalog).items():
            variable=tk.BooleanVar();self.patch_vars[key]=variable
            button=ttk.Checkbutton(self.patch_frame,text=item['label'],variable=variable,
                command=lambda key=key:self.patch_changed(key))
            button.pack(anchor='w',pady=(13,0));self.choice_buttons.append(button)
            ttk.Label(self.patch_frame,text=item['description'],wraplength=620).pack(anchor='w',padx=23,pady=(2,0))
        self.apply_patch_selection(invalidate=False)
        if hasattr(self,'attach_firmware_scroll'):self.attach_firmware_scroll(self.patch_frame)

    def apply_patch_selection(self,*,invalidate=True):
        selection=resolve_selection(self.patch_requested,self.catalog)
        self.patch_requested=set(selection.requested);self.choice.set(selection.choice)
        for key,variable in self.patch_vars.items():variable.set(key in selection.included)
        features=feature_definitions(self.catalog)
        added=selection.report()['dependencies_added']
        self.patch_notice.set('Stock restore selected: the prepared update removes the research patches.' if not selection.included else
            ('Automatically included: '+', '.join(features[key]['label'] for key in added)+'.' if added else
             'Selected patches: '+', '.join(features[key]['label'] for key in selection.included)+'.'))
        if hasattr(self,'delivery_frame'):
            gx9=bool(self.workflow.inspection and model_spec(self.workflow.inspection.model).get('family')=='gx9')
            if gx9 and 'luts' in selection.included:
                self.delivery_frame.pack(before=self.delivery_anchor,fill='x',pady=(12,0))
            else:self.delivery_frame.pack_forget()
        if invalidate and self.workflow.output is not None:
            self.workflow.output=None;self.workflow.manifest=None;self.workflow.enabled=False
            self.card.set(False);self.open_button.configure(state='disabled');self.enable_button.configure(state='disabled')
            self.card_check.configure(state='disabled');self.set_limitations([])
            self.set_steps('Patch selection changed. Prepare new firmware files before installation.')

    def patch_changed(self,key):
        if self.busy:return
        selection=toggle_feature(self.patch_requested,key,self.patch_vars[key].get(),self.catalog)
        self.patch_requested=set(selection.requested);self.apply_patch_selection()

    def set_steps(self,text):
        self.steps.configure(state='normal');self.steps.delete('1.0','end');self.steps.insert('1.0',text);self.steps.configure(state='disabled')

    def set_limitations(self,items):
        self.limitations.configure(state='normal');self.limitations.delete('1.0','end')
        if items:self.limitations.insert('1.0','Patch limitations\n'+'\n'.join('• '+s for s in items))
        self.limitations.configure(state='disabled')

    def start(self,action,operation):
        if self.busy:return
        self.busy=action;self.status.set('Working…')
        for button in (self.read_button,self.build_button,self.enable_button,self.open_button,self.backup_button):button.configure(state='disabled')
        for button in self.choice_buttons:button.configure(state='disabled')
        if self.driver_button:self.driver_button.configure(state='disabled')
        if self.driver_install_button:self.driver_install_button.configure(state='disabled')
        if action=='backup' or action=='prepare' and self.source.get()=='backup':
            self.backup_button.configure(state='normal',text='Pause backup')
        self.card_check.configure(state='disabled')
        if action in ('inspect','prepare'):self.card.set(False)
        def progress(label,done,total):self.events.put(('progress',(label,done,total)))
        def worker():
            try:self.events.put(('done',(action,operation(progress))))
            except Exception as error:self.events.put(('error',(action,error)))
        threading.Thread(target=worker,name='LumixUpdater-'+action,daemon=True).start()

    def poll(self):
        try:
            while True:
                kind,payload=self.events.get_nowait()
                if kind=='progress':
                    label,done,total=payload;self.status.set(label)
                    self.bar.configure(maximum=max(1,total),value=done)
                    continue
                action,result=payload;self.busy=None;self.read_button.configure(state='normal')
                for button in self.choice_buttons:button.configure(state='normal')
                if self.driver_button:self.driver_button.configure(state='normal')
                if self.driver_install_button:self.driver_install_button.configure(state='normal')
                self.backup_button.configure(state='normal',text='Data backup / Resume…')
                self.build_button.configure(state='normal' if self.workflow.inspection else 'disabled')
                if action in ('enable','backup','driver'):
                    ready=bool(self.workflow.inspection and self.workflow.output and self.workflow.manifest
                        and self.workflow.manifest['temporary_flag_needed'])
                    self.enable_button.configure(state='normal' if ready else 'disabled')
                    self.card_check.configure(state='normal' if ready else 'disabled')
                    if self.workflow.output:self.open_button.configure(state='normal')
                if action in ('backup','prepare') and self.close_after_backup:
                    self.root.destroy();return
                if kind=='error':
                    error=result;result=str(error)
                    # Backend readiness is invalidated before a fresh read or
                    # replacement build. Do not leave the former instructions
                    # or controls looking ready after that operation fails.
                    if action in ('inspect','prepare'):
                        self.set_steps('Read the camera and prepare a verified update before installation.')
                        self.set_limitations([])
                    if action=='inspect':
                        self.camera_text.set(result+'\n\nData backup is available without a supported patch profile.')
                    if action=='enable' and self.workflow.output:
                        self.open_button.configure(state='normal')
                    self.status.set('Stopped: '+result)
                    if action=='prepare' and self.source.get()=='download':
                        self.source.set('local')
                        version=model_spec(self.workflow.inspection.model).get('firmware_display','1.1')
                        result+='\n\nIf the download is unavailable, choose the official '+version+' BIN or ZIP for the detected model. Its hash must match.'
                    if sys.platform=='win32' and getattr(error,'driver_setup_needed',False):self.driver_help(result)
                    else:messagebox.showerror('Could not complete this step',result,parent=self.root)
                elif action=='driver':
                    self.status.set('WinUSB is installed. Reconnect the awake service camera and click Read camera.')
                    messagebox.showinfo('USB driver installed',result['message']+
                        ('\n\nWindows reports that a restart is required.' if result.get('rebootRequired') else ''),parent=self.root)
                elif action=='inspect':
                    enabled=result['modified_updates_enabled']
                    _,self.catalog=catalog(self.assets,model=result['model'])
                    self.rebuild_patch_controls()
                    spec=model_spec(result['model']);official=spec.get('official_firmware_available',True)
                    gx9=spec.get('family')=='gx9'
                    if gx9:
                        self.delivery.set('plugin');self.delivery_menu.current(1)
                    else:
                        self.delivery_frame.pack_forget();self.delivery.set('baked');self.delivery_menu.current(0)
                    self.apply_patch_selection(invalidate=False)
                    self.backup_source_button.configure(state='disabled' if gx9 else 'normal')
                    self.backup_button.configure(state='disabled' if gx9 else 'normal')
                    if gx9:
                        if self.source.get()=='backup':self.source.set('download')
                        if self.format.get()=='ahx':self.format_menu.current(2);self.format_changed()
                    self.download_text.set('Download the official '+result['model']+' '+spec.get('firmware_display','1.1')+' firmware' if official else
                        'GM1S has no official update download; use a full backup')
                    for widget in (self.download_button,self.local_button,self.local_choose):
                        widget.configure(state='normal' if official else 'disabled')
                    if not official:self.source.set('backup')
                    self.format_changed()
                    self.camera_text.set(result['model']+' — firmware '+result['firmware']+' (internal '+result['internal_revision']+')\n\n'+
                        (('Current GX9 RAM policy: '+str(result['ram_policy'])+'. Modified updates use policy1. '
                          'RAM inspection does not prove persistence over a power cycle.') if gx9 else
                         ('This camera already accepts custom updates. No temporary USB change is needed.' if enabled else
                          'The update policy is stock. AHX needs no policy change; unsigned BIN/UPD require policy0.')))
                    self.open_button.configure(state='disabled');self.enable_button.configure(state='disabled')
                    self.card.set(False);self.set_steps('Choose a patch and prepare the firmware files.');self.set_limitations([])
                    self.status.set('Camera firmware checked');self.tabs.select(1)
                elif action=='backup':
                    self.backup_source.set(result['folder']);self.source.set('backup')
                    self.status.set('Data backup complete — 32 MiB saved and verified.')
                    messagebox.showinfo('Data backup complete','Saved a complete 32 MiB recovery backup of this camera.\n\n'+
                        str(Path(result['folder'])/'flash32m.bin')+'\n\nSHA-256: '+result['sha256'],parent=self.root)
                elif action=='prepare':
                    self.set_steps(self.workflow.instructions(result).split('\nLimitations:')[0])
                    self.set_limitations(result['candidate']['limitations']);self.card.set(False)
                    self.open_button.configure(state='normal')
                    self.enable_button.configure(state='normal' if result['temporary_flag_needed'] else 'disabled')
                    self.card_check.configure(state='normal' if result['temporary_flag_needed'] else 'disabled')
                    self.status.set('Verified files saved. Copy '+result['update_filename']+' to the SD card.');self.tabs.select(2)
                elif action=='enable':
                    self.open_button.configure(state='normal')
                    self.status.set('Update access verified. Keep the camera awake and powered on.')
                    self.set_steps('Update access is verified.\n\nUnplug USB without switching the camera off or letting it sleep. '
                        'Press Playback, then follow the update confirmation on the camera. Keep power stable until it finishes.\n\n'
                        'If the camera sleeps or restarts before installation, reconnect service USB and click Enable this update again. '
                        'The prepared firmware does not need to be rebuilt.\n\n'
                        'After restart, verify the installed firmware.\n\n'+('GX9 uses policy1; the USB change is live RAM state.' if model_spec(self.workflow.inspection.model).get('family')=='gx9' else STOCK_RESTORE_RESET))
                self.bar.configure(value=0)
        except queue.Empty:pass
        self.root.after(80,self.poll)

    def on_inspect(self):
        self.start('inspect',lambda p:self.workflow.inspect(p))

    def on_install_driver(self):
        if self.busy:return
        from .windows_driver import install_winusb
        # Driver replacement invalidates the previous USB inspection/readiness.
        self.workflow.inspection=None;self.workflow.output=None;self.workflow.manifest=None
        self.workflow.enabled=False;self.card.set(False)
        self.camera_text.set('USB driver installation in progress. Read the camera again after reconnecting.')
        self.set_steps('Read the camera after driver installation, then prepare the update.')
        self.set_limitations([])
        self.start('driver',install_winusb)

    def on_backup(self):
        if self.workflow.inspection and model_spec(self.workflow.inspection.model).get('family')=='gx9':
            messagebox.showinfo('GM data backup','The 32 MiB backup and AHX routes are for GM cameras.',parent=self.root);return
        if self.busy=='backup' or self.busy=='prepare' and self.source.get()=='backup':
            self.backup_cancel.set();self.backup_button.configure(state='disabled')
            self.status.set('Pausing after the current block is saved…');return
        if self.busy:return
        folder=filedialog.askdirectory(parent=self.root,title='Choose an empty backup folder, or the same folder to resume',
            **({'initialdir':str(self.backup_folder)} if self.backup_folder else {}))
        if not folder:return
        self.backup_folder=Path(folder);self.backup_cancel.clear()
        self.start('backup',lambda p:copy_flash(self.backup_folder,self.workflow.transport_factory,p,self.backup_cancel))

    def choose_backup(self):
        folder=filedialog.askdirectory(parent=self.root,title='Choose a completed backup folder, or an empty folder for a resumable copy',
            **({'initialdir':self.backup_source.get()} if self.backup_source.get() else {}))
        if folder:self.backup_source.set(folder);self.source.set('backup')

    def format_changed(self,event=None):
        key=list(FORMATS)[self.format_menu.current()];self.format.set(key);self.format_hint.set(FORMATS[key][1])
        if self.workflow.inspection and model_spec(self.workflow.inspection.model).get('family')=='gx9':
            if key=='ahx':key='upd';self.format_menu.current(2);self.format.set(key)
            startup=('GX7MK3: hold Q.MENU + UP + Playback + AF/AE LOCK while powering on.'
                if self.workflow.inspection.model=='DC-GX7MK3' else 'Global GX9 startup buttons remain unconfirmed.')
            self.format_hint.set('MC282.upd requires established policy1. '+startup if key=='upd' else
                'GX9/GX7MK3: normal Playback update, using the detected model’s filename. Modified firmware requires live policy1; Enable this update is available after preparation.')
            return
        if key=='ahx':self.source.set('backup')

    def source_changed(self):
        if self.source.get()!='backup' and self.format.get()=='ahx':
            self.format_menu.current(2);self.format_changed()

    def choose_file(self):
        path=filedialog.askopenfilename(parent=self.root,title='Official camera firmware',
            filetypes=[('Firmware BIN or ZIP','*.bin *.BIN *.zip *.ZIP'),('All files','*')])
        if path:self.local.set(path);self.source.set('local');self.source_changed()

    def on_prepare(self):
        if self.source.get()=='backup' and not self.backup_source.get():self.choose_backup()
        if self.source.get()=='backup' and not self.backup_source.get():return
        if self.source.get()=='local' and not self.local.get():self.choose_file()
        if self.source.get()=='local' and not self.local.get():return
        parent=filedialog.askdirectory(parent=self.root,title='Choose where to save the prepared firmware')
        if not parent:return
        selection=resolve_selection(self.patch_requested,self.catalog)
        choice=selection.choice;requested=selection.requested
        local=self.local.get() if self.source.get()=='local' else None
        backup=self.backup_source.get() if self.source.get()=='backup' else None
        output_format=self.format.get();self.backup_cancel.clear()
        delivery=self.delivery.get() if 'luts' in selection.included else 'baked'
        model=self.workflow.inspection.model
        destination=Path(parent)/(model_spec(model)['token']+'-'+choice+'-'+datetime.now().strftime('%Y%m%d-%H%M%S'))
        self.open_button.configure(state='disabled');self.enable_button.configure(state='disabled')
        self.start('prepare',lambda p:self.workflow.prepare(requested,destination,local_firmware=local,
            backup_folder=backup,output_format=output_format,delivery=delivery,progress=p,cancel=self.backup_cancel))

    def on_enable(self):
        if not self.card.get():
            messagebox.showinfo('Prepare the card first','Copy the update, insert the card with the camera OFF, then start service mode and reconnect USB.',parent=self.root)
            return
        self.start('enable',lambda p:self.workflow.enable(card_inserted_with_power_off=True,progress=p))

    def open_folder(self):
        if not self.workflow.output:return
        if sys.platform=='win32':
            import os
            os.startfile(str(self.workflow.output))
        else:subprocess.Popen(['open',str(self.workflow.output)])

    def connection_help(self):
        messagebox.showinfo('Connect service USB',
            'Use an awake GM1, GM1S, GM5, GX9 or GX7MK3 in service mode. Close other camera applications, and reconnect the cable if it has slept.\n\n'
            'Windows: the camera service interface must use WinUSB. Install it for the exact camera entry (USB ID04DA:2370), then retry. '
            'Click Install WinUSB on the Camera tab for automatic installation through a separate helper. '
            'Windows USB driver setup provides the manual alternative. '
            'The updater itself does not need administrator access.\n\n'
            'The initial camera check only reads firmware. A temporary RAM flag can be changed after the update is built and the card is prepared.',parent=self.root)

    def driver_help(self,error=None):
        if self.busy:return
        from .windows_driver import INSTRUCTIONS,ZADIG_URL,ZADIG_GUIDE,open_zadig
        dialog=tk.Toplevel(self.root);dialog.title('Windows USB driver setup');dialog.geometry('700x570')
        dialog.minsize(620,520);dialog.transient(self.root)
        frame=ttk.Frame(dialog,padding=20);frame.pack(fill='both',expand=True)
        ttk.Label(frame,text='Install WinUSB for the camera service interface',font=('TkDefaultFont',13,'bold'),
            wraplength=640).pack(anchor='w')
        body=ttk.Frame(frame);body.pack(fill='both',expand=True,pady=(12,10))
        instructions=tk.Text(body,wrap='word',width=1,height=15,relief='flat',font=('TkDefaultFont',11))
        scroll=ttk.Scrollbar(body,orient='vertical',command=instructions.yview)
        instructions.configure(yscrollcommand=scroll.set);scroll.pack(side='right',fill='y')
        instructions.pack(side='left',fill='both',expand=True)
        instructions.insert('1.0',(str(error)+'\n\n' if error else '')+INSTRUCTIONS)
        instructions.configure(state='disabled')
        bind_scrolling(body,instructions)
        ttk.Button(frame,text='Install WinUSB',command=lambda:(dialog.destroy(),self.on_install_driver())).pack(anchor='w',pady=(0,10))
        row=ttk.Frame(frame);row.pack(fill='x')
        ttk.Button(row,text='Download Zadig…',command=lambda:webbrowser.open(ZADIG_URL)).pack(side='left')
        def launch():
            path=filedialog.askopenfilename(parent=dialog,title='Choose official zadig-2.9.exe',
                filetypes=[('Zadig executable','*.exe')])
            if not path:return
            try:open_zadig(path)
            except Exception as exc:messagebox.showerror('Could not start driver setup',str(exc),parent=dialog)
        ttk.Button(row,text='Open downloaded Zadig…',command=launch).pack(side='left',padx=8)
        ttk.Button(row,text='Official guide',command=lambda:webbrowser.open(ZADIG_GUIDE)).pack(side='left')
        ttk.Button(frame,text='Close',command=dialog.destroy).pack(anchor='e',pady=(10,0))

    def close(self):
        if self.busy=='backup' or self.busy=='prepare' and self.source.get()=='backup':
            self.close_after_backup=True;self.backup_cancel.set()
            self.status.set('Saving the current backup block before closing…');return
        if self.busy in ('enable','driver'):
            self.status.set('Finishing USB driver installation…' if self.busy=='driver' else
                'Finishing the camera flag check; keep USB connected.');return
        self.root.destroy()


def main(assets=None):
    root=tk.Tk();App(root,assets=assets);root.mainloop()


def smoke_report(path,assets=None):
    """Open the real desktop UI and inspect its initial state without USB."""
    import json
    class NoCameraWorkflow(Workflow):
        def inspect(self,*args,**kwargs):raise RuntimeError('Camera access is disabled in the GUI smoke check')
    root=tk.Tk();app=App(root,assets=assets,workflow=NoCameraWorkflow(assets=assets))
    results=[];errors=[]
    def check():
        try:
            for geometry in ('840x740','800x690'):
                root.geometry(geometry);root.update()
                for index,page in enumerate(app.pages):
                    app.tabs.select(index);root.update_idletasks()
                    result=dict(geometry=geometry,page=index,width=page.winfo_width(),
                        height=page.winfo_height(),needed_width=page.winfo_reqwidth(),
                        needed_height=page.winfo_reqheight())
                    results.append(result)
                    if result['width']<result['needed_width'] or result['height']<result['needed_height']:
                        errors.append('Page '+str(index)+' does not fit at '+geometry)
            states={name:str(widget.cget('state')) for name,widget in
                (('read',app.read_button),('prepare',app.build_button),('enable',app.enable_button))}
            if states!={'read':'normal','prepare':'disabled','enable':'disabled'}:
                errors.append('Initial camera-write controls are not disabled')
            report=dict(passed=not errors,tk_version=root.tk.call('info','patchlevel'),
                pages=results,initial_controls=states,errors=errors,camera_contacted=False)
            with Path(path).open('x',encoding='utf-8') as stream:
                stream.write(json.dumps(report,indent=2)+'\n')
        finally:root.destroy()
    root.after(600,check);root.mainloop()
    if errors:raise RuntimeError('; '.join(errors))
