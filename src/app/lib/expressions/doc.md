# ARCHITECTURE


# EXPRESSIONS

```python
expression = {
    'operator': '<operator>'
    'arguments': [
        '<argument>',
        '<argument>',
        # ...
    ]
}
```

## OPERATORS

### AND
```python
expression = {
    'operator': 'and'
    'arguments': [
        '<argument>',
        '<argument>',
        # ...
    ]
}
```

where:
- `<argument>`  - some boolean value or boolean expression


### OR
```python
expression = {
    'operator': 'or'
    'arguments': [
        '<argument>',
        '<argument>',
        # ...
    ]
}
```
where:
- `<argument>`  - some boolean value or boolean expression

### NOT
```
expression = {
    'operator': 'not'
    'arguments': [
        '<argument>'
    ]
}
```
where:
- `<argument>`  - some boolean value or boolean expression


### EQ
```
expression = {
    'operator': 'eq'
    'arguments': [
        '<argument>'
        '<argument>'
    ]
}
```
where:
- `<argument>`  - some value or expression

### LOAD_FROM_CONTEXT

```
expression = {
    'operator': 'load_from_context'
    'arguments': [
        '<argument>'
    ]
}
```
where:
- `<argument>`  - some string key from context value

returns:
- value from context
- None if context value not found by key 
