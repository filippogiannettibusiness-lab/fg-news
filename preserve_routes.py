"""Fail if a curator build alters a public route outside its four sections."""
import sys
from pathlib import Path
from artifact_guard import inventory

EDITABLE = {'index.html', 'europe.html', 'italy.html', 'markets.html'}

def verify(prior_archive, candidate_archive):
    prior, candidate = map(inventory, (prior_archive, candidate_archive))
    if prior.keys() != candidate.keys():
        raise ValueError('Candidate changes the set of public routes')
    for name in prior.keys() - EDITABLE:
        if prior[name] != candidate[name]:
            raise ValueError(f'Unexpected static asset change: {name}')

if __name__ == '__main__':
    verify(*map(Path, sys.argv[1:]))
    print('Public route inventory and unchanged assets verified')
