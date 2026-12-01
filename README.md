# NetworksFinal

#to find ip, use "hostname -I" on server, and paste last 3 numbers.

#WASD is to move 

#1-8 to pick a color 

#space to place color block

#Q to escape


#Canvas_client.py goes into dev
#canvas_host.py goes into server
#transport.py goes into both sides


Below are different tests for the checklist

TRANSPORT_LOSS=0 python3 transport_test.py

TRANSPORT_LOSS=0.1 python3 transport_test.py

TRANSPORT_LOSS=0.2 python3 transport_test.py


TRANSPORT_LOSS=0 python3 canvas_host.py

TRANSPORT_LOSS=0.1 python3 canvas_host.py


TRANSPORT_LOSS=0 python3 canvas_client.py
TRANSPORT_LOSS=0.1 python3 canvas_client.py

ping 10.10.1.2

TRANSPORT_DELAY=17.5 python3 burst_test.py
