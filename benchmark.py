"""Reproduce baseline results with python benchmark.py. No QuixBugs data."""
import json
from engine import process

DATA = [
 ('ticket','def ticket(age):\n    if age > 18:\n        return 120\n    return 60',[[12,60],[17,60],[18,120],[30,120]],[[10,60],[19,120]]),
 ('total','def total(price,count): return price+count',[[3,4,12],[2,3,6]],[[0,2,0],[5,5,25]]),
 ('fee','def fee(n): return n>5',[[5,True],[3,False]],[[6,False]]),
 ('limit','def limit(n): return n<10',[[10,True],[11,False],[7,True]],[[9,True],[12,False]]),
 ('difference','def difference(a,b): return a+b',[[5,2,3],[2,6,-4]],[[10,0,10],[3,3,0]]),
 ('even','def even(n): return n%2 != 0',[[4,True],[3,False]],[[0,True],[9,False]]),
 ('divide','def divide(n): return n%3',[[10,3],[6,2]],[[12,4],[2,0]]),
 ('square','def square(x): return x+1',[[2,4],[3,9]],[[4,16],[0,0]]),
 ('threshold','def threshold(x): return x>=12',[[11,True],[10,True],[12,False]],[[9,False],[13,False]]),
 ('absolute','def absolute(x): return x',[[2,2],[-2,2]],[[-3,3],[0,0]])]

def evaluate():
    for name,code,visible,hidden in DATA:
        result=process(dict(code=code,tests=visible,hidden=hidden))
        status=('unresolved' if not result['patch'] else 'passed' if all(t['ok'] for t in result['checks']) else 'rejected')
        yield dict(name=name,original=code,status=status,**result)

if __name__=='__main__':
    print(json.dumps(list(evaluate()),indent=2))
