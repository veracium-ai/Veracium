"""Independent round-6 obligations and controls; all data is synthetic.

Set REVIEW_PIN to the extracted round-6 source. Failures are ordinary assertions,
not xfails. The coverage obligations invoke the submitted tests and observe their
actual inputs or object identities, independently of those tests' assertions.
"""
from pathlib import Path
import importlib.util,json,os,sys,traceback
import pytest

S=Path(os.environ['REVIEW_PIN']).resolve()
sys.path.insert(0,str(S/'src'))

def load(name,path):
    spec=importlib.util.spec_from_file_location(name,path)
    mod=importlib.util.module_from_spec(spec);sys.modules[name]=mod;spec.loader.exec_module(mod)
    return mod

R=load('review_r6_closure',S/'tests/test_0055_r5_closure.py')
T=R.T;V=T.V
from veracium import credentials as C,cli
from veracium.diagnostics import DiagnosticsConfig,Reporter
from pydantic import ValidationError
from pydantic_core import PydanticCustomError

def validation(title,code):
    return ValidationError.from_exception_data(title,[{'type':PydanticCustomError(code,'ordinary detail'),
        'loc':('field',),'input':'ordinary'}])

class DisplayGroup(ExceptionGroup):
    """An ordinary display override; traceback still renders the group's children."""
    def __str__(self):return str(self.args[0])

def cli_defect(monkeypatch,factory):
    def fault(args,parser):raise factory()
    monkeypatch.setitem(cli._VERBS,'selfcheck',fault)
    with pytest.raises(Exception) as caught:cli.main(['selfcheck'])
    assert caught.value.__suppress_context__
    return caught.value,''.join(traceback.format_exception(caught.value))

@pytest.mark.parametrize('carrier',['title','error_type'])
def test_r6_01_cli_validation_metadata_is_not_input(monkeypatch,carrier):
    make=lambda:validation(V.GH if carrier=='title' else 'OrdinaryModel',
                           V.GH if carrier=='error_type' else 'fixed_error')
    exc,shown=cli_defect(monkeypatch,make)
    assert isinstance(exc,ValidationError), 'the structured replacement branch was not reached'
    safe=V.GH not in shown
    assert safe,'the rebuilt validation exception still prints caller-controlled metadata'

def test_r6_01_cli_group_children_are_not_an_unchecked_display(monkeypatch):
    original=DisplayGroup('ordinary',[ValueError(V.GH)])
    assert V.GH in ''.join(traceback.format_exception(original))
    _,shown=cli_defect(monkeypatch,lambda:original)
    safe=V.GH not in shown
    assert safe,'a group child remains in the formatted CLI exception'

@pytest.mark.parametrize('kind',['plain','validation','builtin_group'])
def test_control_ordinary_exception_handling(monkeypatch,kind):
    factory={'plain':lambda:ValueError('ordinary'),
             'validation':lambda:validation('OrdinaryModel','fixed_error'),
             'builtin_group':lambda:ExceptionGroup('ordinary',[ValueError(V.GH)])}[kind]
    _,shown=cli_defect(monkeypatch,factory)
    assert V.GH not in shown
    assert 'withheld' in shown

@pytest.mark.parametrize('route',['binding','mcp'])
@pytest.mark.parametrize('carrier',['validation_code','reason'])
@pytest.mark.parametrize('shaped',[True,False],ids=['input-code','fixed-code'])
def test_r6_01_served_error_metadata_is_closed(tmp_path,monkeypatch,route,carrier,shaped):
    """Inject an ordinary exception with input in metadata behind each boundary."""
    import asyncio
    from veracium import mcp_server as MCP
    from veracium.adapters._surface import Binding
    m=T._mem(tmp_path);reached=[]
    def fault(*args,**kwargs):
        reached.append(True)
        if carrier=='validation_code':
            raise validation('OrdinaryModel',V.GH if shaped else 'fixed_error')
        exc=ValueError('ordinary detail')
        exc.reason=V.GH if shaped else 'fixed_reason'
        raise exc
    monkeypatch.setattr(m,'maintain',fault)
    try:
        if route=='binding':
            call=lambda:Binding(m,user_id='u',capability='direct').call('maintain',{})
        else:
            server=MCP.build_server(m,default_user='u',capability='direct')
            call=lambda:asyncio.run(server.call_tool('maintain',{}))
        with pytest.raises(Exception) as caught:call()
        shown=str(caught.value)
    finally:m.close()
    assert reached==[True], 'the injected validation exception was not reached'
    marker='invalid arguments' if carrier=='validation_code' else 'ValueError'
    assert marker in shown, 'the outward formatter was not reached'
    safe=V.GH not in shown
    assert safe,'the served error prints caller-controlled exception metadata'

CHAIN_IDS=['aws-label','access-label','pin','authorization','quoted-password']

@pytest.mark.parametrize('chain,value',R.CHAINS,ids=CHAIN_IDS)
def test_r6_02_claimed_chain_cuts_reach_the_chain(tmp_path,monkeypatch,chain,value):
    original=Reporter.log_tail;observed=[]
    def observe(self,max_bytes=None):
        raw=Path(self.config.resolved_log_path()).read_bytes()
        cap=max_bytes or self.config.max_report_bytes
        cut=max(0,len(raw)-max(4*cap,1<<20))
        start=raw.index(chain.encode())
        observed.append(start <= cut <= start+len(chain.encode()))
        return original(self,max_bytes)
    monkeypatch.setattr(Reporter,'log_tail',observe)
    R.test_r5_04_a_line_spanning_match_is_withheld_at_every_cut(tmp_path,chain,value)
    assert len(observed)==chain.count('\n')+1
    assert all(observed),'the submitted every-cut test never cuts inside its chain'

@pytest.mark.parametrize('name',['_NoteInCtor','_CauseInCtor'])
def test_r6_02_replacement_case_actually_constructs_a_replacement(monkeypatch,name):
    original=C.withheld_defect;observed=[]
    def observe(exc):
        out=original(exc);observed.append(out is not exc);return out
    monkeypatch.setattr(C,'withheld_defect',observe)
    R.test_r5_05_the_replacement_is_checked_after_construction(getattr(R,name))
    assert observed==[True],'the submitted replacement test returns the original object'

def linked_legacy_episode(tmp_path):
    from veracium.schema import Episode
    m=T._mem(tmp_path);edge=T._seed_edge(m)
    ep=Episode(id='ep-ordinary',user_id='u',date='2026-11-26',summary='ordinary episode',provenance=edge.provenance)
    m.store.add_episode(ep)
    doc=ep.model_dump(mode='json');rid='ep-'+V.GH;doc['id']=rid
    con=m.store._conn
    con.execute('UPDATE episodes SET id=?,json=? WHERE id=?',(rid,json.dumps(doc),ep.id));con.commit()
    return m,edge.id,rid

def test_r6_02_redaction_return_is_not_only_a_caller_echo(tmp_path):
    m,target,related=linked_legacy_episode(tmp_path)
    try:receipt=m.redact('u',edge_id=target,reason='operator_policy')
    finally:m.close()
    assert not receipt.repeated and V.GH not in target
    assert any(d['id']==related for d in receipt.surviving_derived), 'the related-record return was not reached'
    assert R.RETURN_CENSUS['redact']!='caller-echo', 'the census omits ids that the caller did not pass'

def test_control_served_related_receipt_is_projected(tmp_path):
    from veracium.adapters._surface import Binding
    m,target,related=linked_legacy_episode(tmp_path)
    try:out=Binding(m,user_id='u',capability='direct').call('forget_fact',{'edge_id':target})
    finally:m.close()
    assert out.get('ok') is True
    assert V.GH not in json.dumps(out)

@pytest.mark.parametrize('chain,value',R.CHAINS,ids=CHAIN_IDS)
def test_control_correctly_placed_chain_cuts_withhold(tmp_path,chain,value):
    """Place the real cut at every chain line, keeping the value near the tail."""
    window=1<<20;after=''.join(f'ordinary line {i}\n' for i in range(20))
    starts=[0]+[i+1 for i,c in enumerate(chain) if c=='\n']
    for i,offset in enumerate(starts):
        lead='prefix\n';target=len(lead.encode())+offset
        if offset<len(chain):
            bare=(lead+chain+value+'\n'+after).encode()
            padding=window+target-len(bare)
            text=lead+chain+'\n'*padding+value+'\n'+after
        else:
            bare=(lead+chain+value+'\n'+after).encode()
            padding=window+target-len(bare)
            text=lead+chain+value+'\n'+'\n'*padding+after
        raw=text.encode();assert len(raw)-window==target
        assert value.strip('"') not in C.mask_text(text)
        p=tmp_path/f'correct-cut-{i}.log';p.write_bytes(raw)
        tail=Reporter(DiagnosticsConfig(log_path=str(p),max_report_bytes=1024,redact=False)).log_tail()
        assert value.strip('"') not in tail and 'ordinary line 19' in tail

@pytest.mark.parametrize('depth',[1,3,10])
def test_control_nested_guard_keys_and_unchanged_legacy_keys(depth):
    from veracium.store.sqlite import _cred_introduced
    new={V.GH:2};old={V.GH:1}
    for _ in range(depth):new={'nested':[new]};old={'nested':[old]}
    hit=_cred_introduced(new,None)
    assert hit is not None and V.GH not in hit[0]
    assert _cred_introduced(new,old) is None

@pytest.mark.parametrize('form',['ascii','invisible','fullwidth'])
def test_control_normalised_marker_across_real_window_cut(tmp_path,form):
    armour='-'*5
    begin=armour+'BEGIN PRIVATE KEY'+armour
    end=armour+'END PRIVATE KEY'+armour
    if form=='invisible':begin='\u200b'.join(begin);end='\u200b'.join(end)
    if form=='fullwidth':
        convert=lambda s:''.join(chr(ord(c)+0xfee0) if 33<=ord(c)<=126 else c for c in s)
        begin,end=convert(begin),convert(end)
    lead=b'ordinary prefix\n';beg=(begin+'\n').encode();ending=(end+'\n').encode()
    after=b''.join(f'ordinary line {i}\n'.encode() for i in range(20));window=1<<20
    offset=len(beg)//2;need=window+offset-len(beg)-len(ending)-len(after)
    unit=b'REVIEWBODY0000000000000000\n';n,r=divmod(need,len(unit))
    body=unit*n+(b'Q'*(r-1)+b'\n' if r else b'')
    raw=lead+beg+body+ending+after
    assert len(raw)-window==len(lead)+offset and len(body)==need
    assert 'REVIEWBODY' not in C.mask_text(raw.decode())
    p=tmp_path/'normalised-marker.log';p.write_bytes(raw)
    tail=Reporter(DiagnosticsConfig(log_path=str(p),max_report_bytes=1024,redact=False)).log_tail()
    assert 'REVIEWBODY' not in tail and 'ordinary line 19' in tail
