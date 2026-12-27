"""Small reproducible supervised preference model for scalar comparisons."""
import math
import operator
import re

OPS={'<':operator.lt,'<=':operator.le,'>':operator.gt,'>=':operator.ge,'==':operator.eq,'!=':operator.ne}
TOKEN=re.compile(r'===|!==|<=|>=|==|!=|<|>')


def features(original, candidate, threshold, inputs):
    # All candidates already satisfy visible examples.
    return (1, int(original[0]==candidate[0]), int(candidate in ('==','!=')),
            int(threshold in inputs), int(min(inputs)<threshold<max(inputs)),
            int(len(original)!=len(candidate)),int(original in ('==','!=')))


def groups(cuts):
    for cut in cuts:
        for truth,oracle in OPS.items():
            for bug,broken in OPS.items():
                for offsets in ((-1,0),(0,1),(-2,2),(-3,0,3),(-3,-1),(1,3)):
                    xs=[cut+x for x in offsets]
                    if all(oracle(x,cut)==broken(x,cut) for x in xs):continue
                    options=[(features(bug,k,cut,xs),int(k==truth)) for k,f in OPS.items()
                             if all(f(x,cut)==oracle(x,cut) for x in xs)]
                    if len(options)>1:yield options


def fit():
    weights=[0.0]*7
    training=list(groups([-7,0,12]))
    for _ in range(45):
        grad=[0.0]*7
        for group in training:
            for x,y in group:
                error=y-predict(weights,x)
                for i,value in enumerate(x):grad[i]+=value*error
        weights=[w+0.45*g/len(training) for w,g in zip(weights,grad)]
    return weights


def predict(weights,x):
    return 1/(1+math.exp(-sum(w*v for w,v in zip(weights,x))))


WEIGHTS=fit()


def report():
    held=list(groups([23,41]))
    return dict(version='comparison-v1',trainGroups=len(list(groups([-7,0,12]))),groups=len(held),
                first=sum(g[0][1] for g in held),
                learned=sum(max(g,key=lambda row:predict(WEIGHTS,row[0]))[1] for g in held))


def rank(data,patch,options):
    original=TOKEN.findall(data['code'])
    match=re.search(r'(?:===|!==|<=|>=|==|!=|<|>)\s*(-?\d+)\b',data['code'])
    if len(original)!=1 or not match or not options or any(len(r)!=2 or type(r[0]) is not int for r in data['tests']):return []
    ranked=[]
    for i,source in enumerate([patch]+[o['source'] for o in options]):
        ops=TOKEN.findall(source)
        if len(ops)!=1:return []
        x=features(original[0][:2],ops[0][:2],int(match[1]),[r[0] for r in data['tests']])
        ranked.append(dict(candidate=i,operator=ops[0],score=round(predict(WEIGHTS,x),4)))
    return sorted(ranked,key=lambda r:-r['score'])


if __name__=='__main__':print(report())
