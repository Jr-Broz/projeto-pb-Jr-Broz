import os
from glob import glob
from setuptools import setup

pacote = 'aracne_sim'


def arvore(raiz):
    """Todos os arquivos de raiz/ e subpastas, no formato do data_files.

    As placas ficam em models/placa_x/materials/textures/. Um glob simples
    nao desce ate lá, e o resultado seria uma sala vazia: o Gazebo nao
    acha o modelo e segue em frente sem reclamar.
    """
    saida = []
    for pasta, _, arquivos in os.walk(raiz):
        if not arquivos:
            continue
        saida.append((os.path.join('share', pacote, pasta),
                      [os.path.join(pasta, a) for a in arquivos]))
    return saida


setup(
    name=pacote,
    version='0.8.0',
    packages=[pacote],
    data_files=[
        ('share/ament_index/resource_index/packages',
         ['resource/' + pacote]),
        ('share/' + pacote, ['package.xml']),
        ('share/' + pacote + '/launch', glob('launch/*.launch.py')),
        ('share/' + pacote + '/urdf', glob('urdf/*')),
        ('share/' + pacote + '/worlds', glob('worlds/*')),
        ('share/' + pacote + '/config', glob('config/*')),
        ('share/' + pacote + '/modelo', glob('modelo/*.onnx')),
    ] + arvore('models'),
    install_requires=['setuptools'],
    zip_safe=True,
    maintainer='Joao Rafael Broz dos Santos',
    maintainer_email='euejaojaoeeu@gmail.com',
    description='Simulacao 3D do ARACNE no Gazebo Harmonic.',
    license='MIT',
    tests_require=['pytest'],
    entry_points={'console_scripts': [
            'laser_virtual = aracne_sim.laser_virtual:main',
            'rota = aracne_sim.rota:main',
            'segmentador = aracne_sim.segmentador:main',
        'passeio = aracne_sim.passeio:main',
        'salvar_frame = aracne_sim.salvar_frame:main',
        'vigia = aracne_sim.vigia:main',
    ]},
)
