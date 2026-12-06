#!/usr/bin/env python3
"""Check original USB source/C artifacts and publish byte-free coverage facts.

No native CPU or decompiler is rerun. Every retained instruction row is checked
against its pinned original image; C text and exporter/manifest hashes are
checked separately. C emission is not command semantics or equivalence proof.
"""
import argparse
from collections import Counter,defaultdict
import hashlib
import json
from pathlib import Path


def sha(b):return hashlib.sha256(b).hexdigest()
def require(ok,why):
    if not ok:raise ValueError(why)
def load(p):return json.loads(p.read_text())


def audit(a):
    catalog_raw=a.catalog.read_bytes();catalog=json.loads(catalog_raw)
    inventory={};model_counts={};originals={};commands=[]
    for m in catalog['models']:
        name=m['model'];inventory[name]={}
        for row in m['service']:
            if row['kind'] in ('handler','conditional'):
                inventory[name][('service',row['opcode'])]=row
        for namespace,key in (('SCSI','CBW'),('E5','E5')) if name=='GX9' else (('SCSI','commands'),('E5','E5_selectors')):
            for row in m['SCSI'][key]:
                active=(row['kind']=='handler') if name=='GX9' else row.get('recognized') if namespace=='SCSI' else row['kind']=='bank_transfer'
                if active:inventory[name][(namespace,row.get('opcode',row.get('selector')))]=row
        model_counts[name]=dict(Counter(ns for ns,op in inventory[name]))
    require(sum(len(rows) for rows in inventory.values())==481,'Active command denominator differs')
    atlas_summary=load(a.atlas/'summary.json')
    require(atlas_summary['catalog_sha256']==sha(catalog_raw)
        and atlas_summary['source_sha256']==sha((a.atlas/'collector-source.py').read_bytes()),'Atlas source/catalog differs')
    manifests={};instruction_rows=0;call_sites=0;table_count=0
    for row in atlas_summary['models']:
        name=row['model'];path=a.atlas/name.lower()/'manifest.json';raw=path.read_bytes();m=json.loads(raw)
        require(sha(raw)==row['manifest_sha256'] and m['static_only'] and not m['semantic_completion_claimed'],'Atlas manifest/scope differs')
        require({(c['namespace'],c['opcode']) for c in m['commands']}==set(inventory[name])
            and len(m['commands'])==len(inventory[name]),'Missing/duplicate command entry')
        manifests[name]=m
        for image in m['images']:
            data=Path(image['path']).read_bytes();require(len(data)==image['size'] and sha(data)==image['sha256'],'Original image differs')
            originals[(name,image['address'])]=data
        for f in m['functions']:
            listing=a.atlas/name.lower()/'listings'/f'{f["entry"]:08x}.txt'
            require(sha(listing.read_bytes())==f['listing_sha256'],'Retained original listing differs')
            for i in f['instructions']:
                raw=original(name,m,i['at'],i['size'],originals)
                require(raw==bytes.fromhex(i['hex']) and len(raw)==i['size'],'Original instruction bytes differ')
                instruction_rows+=1
            for t in f['tables']:
                size=t['count']*(1 if t['kind']=='tbb' else 2 if t['kind']=='tbh' else 4)
                b=original(name,m,t['base'],size,originals);require(sha(b)==t['sha256'],'Original branch table differs');table_count+=1
            for call in f['calls']:
                i=next(i for i in f['instructions'] if i['at']==call['at']);b=bytes.fromhex(i['hex'])
                if m['architecture']=='MN103':
                    n=2 if b[0]==0xcd else 4
                    require(b[0] in (0xcd,0xdd) and call['target']==call['at']+int.from_bytes(b[1:n+1],'little',signed=True)
                        and call['frame']==b[-1],'Original CALL displacement/frame differs')
                call_sites+=1
    # Later view/ABI exports replace matching entries but do not increase the
    # number of unique recovered routines. Earlier failures remain preserved.
    batches=[(a.primary,a.atlas),(a.frontier_export,a.frontier),(a.views,a.frontier),(a.frontier_views,a.frontier)]
    batches += [(Path(root),Path(source)) for root,source in a.overlay]
    selected={};export_receipts=[];export_instruction_rows=0
    for root,source in batches:
        top=load(root/'summary.json');retained=(root/'exporter-source.java').read_bytes()
        for invocation_path in sorted(root.glob('*/invocation.json')):
            folder=invocation_path.parent;invocation=load(invocation_path);export=folder/'export';raw=(export/'summary.json').read_bytes();r=json.loads(raw)
            require(invocation['exit_code']==0 and invocation['exporter_sha256']==r['exporter_sha256']==sha(retained)
                and sha((export/'exporter.java').read_bytes())==sha(retained),'Exporter provenance differs')
            manifest=source/folder.name/'manifest.json';manifest_raw=manifest.read_bytes();m=json.loads(manifest_raw);name=m['model']
            require(m['images']==manifests[name]['images'],'Export image provenance differs from atlas')
            for f in m['functions']:
                for i in f['instructions']:
                    require(original(name,m,i['at'],i['size'],originals)==bytes.fromhex(i['hex']),'Overlay source instruction differs')
                for t in f['tables']:
                    width=1 if t['kind']=='tbb' else 2 if t['kind']=='tbh' else 8 if t['kind']=='MN103_hashed_vector' else 4
                    require(sha(original(name,m,t['base'],t['count']*width,originals))==t['sha256'],'Overlay original branch-table hash differs')
            require(r['manifest_sha256']==invocation['manifest_sha256']==sha(manifest_raw)
                and r['automatic_pseudocode_only'] and not r['semantic_equivalence_established']
                and not r['rebuildable_firmware_source'] and not r['camera_contacted'],'C manifest/scope differs')
            functions={f['entry']:f for f in m['functions']}
            rows=(export/'instructions.tsv').read_text().splitlines()
            require(rows[0]=='entry\taddress\tbytes_hex\tlength\tmnemonic\ttext','C instruction table header differs')
            counts=Counter()
            for line in rows[1:]:
                entry,address,code,size,mnemonic,text=line.split('\t',5);entry=int(entry,16);address=int(address,16);size=int(size)
                require(entry in functions and original(name,m,address,size,originals)==bytes.fromhex(code),'Exported SLEIGH instruction differs from original')
                counts[entry]+=1;export_instruction_rows+=1
            emitted=0
            for f in r['results']:
                require(f['entry'] in functions and f['completed'] and 'file' in f and counts[f['entry']]>0,'C export incomplete/empty')
                path=export/f['file'];b=path.read_bytes();code=b.split(b'*/\n\n',1)[1]
                require(sha(b)==f['file_sha256'] and sha(code)==f['c_sha256'],'C text/file hash differs')
                selected[(name,f['entry'])]=dict(model=name,entry=f['entry'],file=str(path),file_sha256=sha(b),bytes=len(b),
                    warnings=f['warnings'],bad_stack_base=f['bad_stack_base'],bad_data=f['bad_data'],unimplemented=f['unimplemented'],
                    source_unresolved_flow=f['source_unresolved_flow'],instruction_rows=counts[f['entry']])
                emitted+=1
            export_receipts.append(dict(model=name,directory=folder.name,emitted=emitted,retained_failures=len(r['failures']),summary_sha256=sha(raw),
                original_switch_annotations=r.get('original_switch_annotations',0),
                original_tail_call_annotations=r.get('original_tail_call_annotations',0)))
    require(len(selected)==a.expected_functions,'Unique C function count differs')
    per_model=[]
    for name in inventory:
        functions=[v for (model,entry),v in selected.items() if model==name]
        per_model.append(dict(model=name,active_commands=len(inventory[name]),namespaces=model_counts[name],
            unique_C_functions=len(functions),C_bytes=sum(f['bytes'] for f in functions),
            C_warning_functions=sum(f['warnings'] for f in functions),bad_stack_functions=sum(f['bad_stack_base'] for f in functions),
            bad_data_functions=sum(f['bad_data'] for f in functions),unimplemented_functions=sum(f['unimplemented'] for f in functions)))
        for (namespace,opcode),row in sorted(inventory[name].items()):
            item=dict(model=name,namespace=namespace,opcode=opcode,routing_audited=True,handler_semantics_complete=False,
                physical_completion_proven=False)
            if namespace=='service':
                item['entry_points']=[x['address'] for x in row['targets']]
                item['generic_formatter_schema']=row.get('generic_formatter_schema')
            else:item['entry_points']=[row['target']]
            item['C_entry_available']=all((name,entry&~1 if name=='GX9' else entry) in selected for entry in item['entry_points'])
            if namespace=='SCSI':
                dispatcher=next(f['entry'] for f in manifests[name]['functions'] if 'SCSI_dispatcher' in f['roles'])
                item['enclosing_dispatcher_C_available']=(name,dispatcher) in selected
            commands.append(item)
    a.out.mkdir(parents=True,mode=0o700,exist_ok=False);(a.out/'auditor-source.py').write_bytes(Path(__file__).read_bytes())
    private=dict(schema=1,passed=True,functions=list(selected.values()),exports=export_receipts)
    (a.out/'private-functions.json').write_text(json.dumps(private,indent=2)+'\n')
    r=dict(schema=1,passed=True,models=per_model,active_command_model_pairs=481,unique_C_functions=len(selected),
        atlas_instruction_rows=instruction_rows,atlas_direct_call_sites=call_sites,original_branch_tables=table_count,
        exported_instruction_rows=export_instruction_rows,export_receipts=export_receipts,commands=commands,
        catalog_sha256=sha(catalog_raw),atlas_sha256=sha((a.atlas/'summary.json').read_bytes()),
        auditor_sha256=sha(Path(__file__).read_bytes()),native_CPU_rerun=False,camera_contacted=False,
        automatic_pseudocode_only=True,semantic_equivalence_established=False,
        scope=f'481 active command/model entries accounted for; original instruction/branch table/direct CALL provenance and{len(selected)} unique private C exports checked. C emission and validation effort are not protocol completion. Retained instruction rows are checked; decompiled C equivalence, unknown types/ABI/device effects and whole-firmware decompilation remain unproved.')
    (a.out/'summary.json').write_text(json.dumps(r,indent=2)+'\n')
    print(json.dumps(dict(passed=True,commands=481,unique_C_functions=len(selected),models=per_model)),flush=True)


def original(name,m,at,size,images):
    owners=[i for i in m['images'] if i['address']<=at<at+size<=i['address']+i['size']]
    require(len(owners)==1,'Original source extent differs '+hex(at))
    base=owners[0]['address'];return images[(name,base)][at-base:at-base+size]


if __name__=='__main__':
    ap=argparse.ArgumentParser(description=__doc__)
    for name in ('atlas','primary','frontier','frontier-export','views','frontier-views','out'):ap.add_argument('--'+name,type=Path,required=True)
    ap.add_argument('--catalog',type=Path,default=Path('evidence/lumix-usb-protocol-map.json'))
    ap.add_argument('--overlay',nargs=2,action='append',default=[],metavar=('EXPORT','SOURCE'))
    ap.add_argument('--expected-functions',type=int,default=1318)
    audit(ap.parse_args())
