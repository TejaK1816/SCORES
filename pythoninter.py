import numpy as np

x=np.array([1, 2, 3])
y=np.array([[4, 5, 6],[7, 8, 9]])
print(x)
print(y)
#addition
print("Addition",x+5)
print("Addition",y+x)
print("transpose\n",y.T)
print("mean:",y.mean())
print("mean:",x.mean())
print("mean:",np.mean(y))